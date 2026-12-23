import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import io
# 如果你有全局样式，可以解除下面这行的注释
# from utils import apply_custom_css

# 设置页面配置
st.set_page_config(page_title="成绩深度诊断", page_icon="🎓")
# apply_custom_css()

st.title("🎓 学生成绩深度诊断系统")
st.write("上传包含 **姓名、学号(可选)、班级(可选)、学校(可选)、城市(可选)** 以及 **各科成绩** 的 Excel 或 CSV 文件。")
st.write("---")

# 1. 文件上传
uploaded_file = st.file_uploader("上传成绩报表", type=["csv", "xlsx", "xls"])

if uploaded_file is not None:
    try:
        # 读取文件
        if uploaded_file.name.endswith('.csv'):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)
        
        # --- 智能模糊识别列名 ---
        col_map = {}
        aliases = {
            'name': ['姓名', '名字', '学生', '学生姓名'],
            'id': ['学号', '编号', 'id', '考号'],
            'class': ['班级', '班'],
            'school': ['学校', '校'],
            'city': ['城市', '市', '地区']
        }
        for key, words in aliases.items():
            for col in df.columns:
                if any(word in str(col) for word in words):
                    col_map[key] = col
                    break
        
        if 'name' not in col_map:
            st.error("❌ 表格中未识别到【姓名】列，请检查表头是否包含'姓名'或'名字'。")
        else:
            # 自动识别成绩列（纯数字列）
            non_subject_cols = list(col_map.values())
            subjects = [col for col in df.columns if col not in non_subject_cols and pd.api.types.is_numeric_dtype(df[col])]
            
            if not subjects:
                st.error("❌ 未识别到任何纯数字的成绩列！请确保您的分数是数字格式。")
            else:
                df['总分'] = df[subjects].sum(axis=1)
                
                st.success(f"✅ 成功加载 {len(df)} 条数据！识别到科目：{', '.join(subjects)}")
                
                # 显示预览
                with st.expander("预览上传的数据 (前5行)", expanded=False):
                    st.dataframe(df.head(5), use_container_width=True)
                
                st.write("---")
                # --- 查询区域 ---
                st.subheader("🔍 查询并生成报告")
                
                # 使用 form 表单，避免输入时页面频繁刷新
                with st.form("query_form"):
                    col1, col2 = st.columns(2)
                    with col1:
                        name_input = st.text_input("输入学生姓名 (推荐)", placeholder="例如: 张三").strip()
                    with col2:
                        id_input = st.text_input("输入学号 (选填，用于区分同名)", placeholder="例如: 2023001").strip()
                        
                    submit_btn = st.form_submit_button("⚡ 开始分析", type="primary")

                # 点击按钮后执行逻辑
                if submit_btn:
                    if not name_input and not id_input:
                        st.warning("⚠️ 请至少输入姓名或学号！")
                    else:
                        # 匹配逻辑
                        name_col = col_map['name']
                        id_col = col_map.get('id')
                        matches = pd.DataFrame()
                        
                        # 1. 优先按姓名查
                        if name_input:
                            matches = df[df[name_col].astype(str).str.strip() == name_input]
                            
                            # 2. 如果有重名，且用户填了学号，就在重名结果里按学号过滤
                            if len(matches) > 1 and id_input and id_col:
                                matches = matches[matches[id_col].astype(str).str.strip() == id_input]
                        # 3. 如果没填姓名只填了学号，直接按学号查
                        elif id_input and id_col:
                            matches = df[df[id_col].astype(str).str.strip() == id_input]
                        
                        # ====== 下面是接你原本的代码（从 if matches.empty: 开始） ======
                        
                        if matches.empty:
                            st.error(f"❌ 未找到该学生（姓名：{name_input or '无'}，学号：{id_input or '无'}）。")
                        
                        elif len(matches) > 1:
                            st.warning(f"⚠️ 找到 {len(matches)} 名匹配的学生！为了防止查错，请在右侧补充该学生的【学号】。")
                            if id_col:
                                st.info(f"当前匹配到的学号有：{', '.join(matches[id_col].astype(str).tolist())}")
                            else:
                                st.error("表格中缺乏学号列，无法精准定位重名学生。")
                        
                        else:
                            # 锁定唯一学生
                            student_row = matches.iloc[0]
                            scores = student_row[subjects].values.astype(float)
                            total_score = student_row['总分']
                            
                            # 排名计算辅助
                            def get_rank_info(subset_df):
                                if subset_df is None or len(subset_df) == 0: return "N/A", 0, 0, "⬜"*10
                                total_students = len(subset_df)
                                rank = subset_df['总分'].rank(ascending=False, method='min')[student_row.name]
                                percentile = (1 - (rank - 1) / total_students) * 100
                                filled = int(percentile / 10)
                                bar = "🟩" * filled + "⬜" * (10 - filled)
                                return int(rank), total_students, percentile, bar

                            # 获取对比群体
                            class_name = student_row[col_map['class']] if 'class' in col_map else None
                            class_df = df[df[col_map['class']] == class_name] if class_name is not None else None
                            
                            rank_c, total_c, pct_c, bar_c = get_rank_info(class_df)
                            school_df = df[df[col_map['school']] == student_row[col_map['school']]] if 'school' in col_map else None
                            rank_s, total_s, pct_s, bar_s = get_rank_info(school_df)
                            city_df = df[df[col_map['city']] == student_row[col_map['city']]] if 'city' in col_map else None
                            rank_city, total_city, pct_city, bar_city = get_rank_info(city_df)

                            # 偏科诊断
                            std_dev = np.std(scores)
                            bias_level = "严重偏科 🔴" if std_dev > 15 else ("有一定偏科 🟡" if std_dev > 8 else "发展均衡 🟢")
                            max_idx, min_idx = np.argmax(scores), np.argmin(scores)
                            
                            st.write("---")
                            st.subheader(f"👤 {student_row[name_col]} 的成绩分析报告")
                            
                            # 雷达图和排名数据分列展示
                            layout_col1, layout_col2 = st.columns([1, 1.2])
                            
                            with layout_col1:
                                # 画雷达图
                                compare_df = class_df if class_df is not None else df
                                class_avg = compare_df[subjects].mean().values
                                class_max = compare_df[subjects].max().values
                                
                                categories = subjects + [subjects[0]]
                                student_scores_closed = list(scores) + [scores[0]]
                                class_avg_closed = list(class_avg) + [class_avg[0]]
                                class_max_closed = list(class_max) + [class_max[0]]

                                fig = go.Figure()
                                fig.add_trace(go.Scatterpolar(r=class_max_closed, theta=categories, fill='toself', fillcolor='rgba(54, 162, 235, 0.1)', line=dict(color='rgba(54, 162, 235, 0.5)', width=1, dash='dot'), name='参考最高分'))
                                fig.add_trace(go.Scatterpolar(r=class_avg_closed, theta=categories, fill='none', line=dict(color='#a0a0a0', width=1, dash='dash'), name='参考平均分'))
                                fig.add_trace(go.Scatterpolar(r=student_scores_closed, theta=categories, fill='toself', fillcolor='rgba(52, 211, 153, 0.3)', line=dict(color='#34d399', width=2), name=student_row[name_col]))
                                fig.update_layout(polar=dict(radialaxis=dict(visible=True)), showlegend=True, margin=dict(l=30, r=30, t=30, b=30), height=400)
                                
                                st.plotly_chart(fig, use_container_width=True)

                            with layout_col2:
                                # 排名展示
                                st.markdown("#### 🌐 竞争格局排名")
                                st.markdown(f"**🏫 班级排名**：第 **{rank_c}** 名 / 共 {total_c} 人")
                                st.progress(pct_c / 100, text=f"{bar_c} 击败了 {pct_c:.1f}% 的同学")
                                
                                st.markdown(f"**🏢 全校排名**：第 **{rank_s}** 名 / 共 {total_s} 人")
                                st.progress(pct_s / 100, text=f"{bar_s} 击败了 {pct_s:.1f}% 的同学")
                                
                                st.markdown(f"**🏙️ 全市排名**：第 **{rank_city}** 名 / 共 {total_city} 人")
                                st.progress(pct_city / 100, text=f"{bar_city} 击败了 {pct_city:.1f}% 的同学")
                                
                                st.markdown("#### 🧬 深度诊断")
                                st.info(f"**偏科指数**：{bias_level} (标准差: {std_dev:.2f})\n\n"
                                        f"**最优势科目**：{subjects[max_idx]} ({scores[max_idx]}分)\n\n"
                                        f"**最薄弱科目**：{subjects[min_idx]} ({scores[min_idx]}分)")
                                                            # ==========================================
                            # 准备导出的数据
                            # ==========================================
                            report_text = f"【{student_row[name_col]} 的成绩分析报告】\n\n"
                            report_text += f"总分: {total_score}\n"
                            report_text += f"班级排名: 第 {rank_c} 名 / 共 {total_c} 人 (击败 {pct_c:.1f}%)\n"
                            report_text += f"全校排名: 第 {rank_s} 名 / 共 {total_s} 人 (击败 {pct_s:.1f}%)\n"
                            report_text += f"全市排名: 第 {rank_city} 名 / 共 {total_city} 人 (击败 {pct_city:.1f}%)\n"
                            report_text += f"偏科指数: {bias_level} (标准差: {std_dev:.2f})\n"
                            report_text += f"最优势科目: {subjects[max_idx]} ({scores[max_idx]}分)\n"
                            report_text += f"最薄弱科目: {subjects[min_idx]} ({scores[min_idx]}分)\n\n"
                            report_text += "各科成绩明细:\n"
                            for i, subj in enumerate(subjects):
                                report_text += f"- {subj}: {scores[i]}分\n"
                            
                            # 导出 CSV 数据
                            export_df = pd.DataFrame({
                                "科目": subjects,
                                "分数": scores
                            })
                            csv_data = export_df.to_csv(index=False).encode('utf-8-sig')

                            # ==========================================
                            # 准备 HTML 网页版报告
                            # ==========================================
                            import plotly.io as pio
                            fig_html = pio.to_html(fig, full_html=False, include_plotlyjs='cdn')
                            
                            full_html = f"""
                            <html>
                            <head>
                                <meta charset="utf-8">
                                <title>{student_row[name_col]} 的成绩分析报告</title>
                                <style>
                                    body {{ font-family: Arial, sans-serif; padding: 20px; max-width: 800px; margin: auto; }}
                                    .report-box {{ background-color: #f8f9fa; padding: 20px; border-radius: 10px; margin-bottom: 20px; }}
                                </style>
                            </head>
                            <body>
                                <h1>👤 {student_row[name_col]} 的成绩分析报告</h1>
                                <div class="report-box">
                                    <pre style="white-space: pre-wrap; font-family: inherit;">{report_text}</pre>
                                </div>
                                <h2>📊 能力雷达图</h2>
                                {fig_html}
                            </body>
                            </html>
                            """

                            # ==========================================
                            # 渲染下载按钮
                            # ==========================================
                            st.write("---")
                            st.subheader("📥 导出诊断报告")
                            
                            col_btn1, col_btn2 = st.columns(2)
                            with col_btn1:
                                st.download_button(
                                    label="📄 下载文字版报告 (.txt)",
                                    data=report_text,
                                    file_name=f"{student_row[name_col]}_成绩分析报告.txt",
                                    mime="text/plain",
                                    use_container_width=True
                                )
                            with col_btn2:
                                st.download_button(
                                    label="📊 下载成绩数据 (.csv)",
                                    data=csv_data,
                                    file_name=f"{student_row[name_col]}_成绩数据.csv",
                                    mime="text/csv",
                                    use_container_width=True
                                )
                            
                            st.download_button(
                                label="🌐 下载带图表的完整报告 (.html)",
                                data=full_html,
                                file_name=f"{student_row[name_col]}_完整报告.html",
                                mime="text/html",
                                type="primary",
                                use_container_width=True
                            )

    except Exception as e:
        st.error(f"解析或分析时出错：{str(e)}")