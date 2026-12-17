# 02 · 私人棋院 / 界面规范

## 取舍与依据

采用任务型界面与阅读界面混合原则：先选择下一步，再显示证据。按照冻结稿优先离线、原生 CSS、系统字体回退，不接运行时 CDN。功能不是营销首页；不用仪表数字占据首屏。设计成私人书房里的棋桌：浅象牙纸、墨绿布面、极少量黄铜色书签，暗处仍有可读的浅鼠尾草层级。

- [Apple 侧栏](https://developer.apple.com/design/human-interface-guidelines/sidebars)、[深色模式](https://developer.apple.com/design/human-interface-guidelines/dark-mode)：用层级与一致的图形表示去向，收起保留图标和名称；暗色重建语义，不用反相滤镜。
- [Notion 侧栏](https://www.notion.com/help/navigate-with-the-sidebar)把收藏、最近访问与常驻入口放在可预期的位置。这里固定学习、研棋、个人三条路径，首页按真实练习及未完成学习内容组织，不复制页面树。
- [Lichess 分析](https://lichess.org/analysis)和[研究](https://lichess.org/study)：尊重棋盘、棋谱、工具的角色；[Chess.com 复盘](https://support.chess.com/en/articles/8584089-how-does-game-review-work)用整局、关键局面、单步反馈串联不同粒度。保留本项目证据与分支语义，紧邻棋盘安排行棋控制。
- [Chessable 官方产品介绍](https://apps.apple.com/us/app/chessable-study-chess-smarter/id1523279049)和 [Khan Academy 掌握度](https://support.khanacademy.org/hc/en-us/articles/115002552631-What-are-Course-and-Unit-Mastery)：区分“看过”和“做过”，把下一道练习交给已有推荐。Chessable 主网站无法直接抓取，使用开发商在 App Store 的产品资料，没有冒充登录实测。
- [Claude Research](https://support.claude.com/en/articles/11088861-use-research-on-claude)：长任务保留范围、结果、来源、取消和确认；工具状态依据已有事件，不展示想象的进度或推理。

以上用于功能设计调研，不复制图形、页面或棋类资产。参考不是相似度目标。

## 视觉语法

- 正文 15px / 1.72，阅读 16px / 1.82，说明 13px / 1.55，标尺最小 11px，标题 20–30px，正文段间 0.8em。重点章节用系统宋体族；界面使用系统无衬线，棋谱与数据优先等宽数字和 Consolas。界面与正文末级均使用本机已安装字体，不上传下载字库。
- 间距 4 / 8 / 12 / 16 / 20 / 24 / 32 / 48px。轻分隔线、6px 小圆角、10px 表面、14px 重点面板，阴影仅弹层或关键棋盘。阅读上限约 72ch，常规应用约 1160px，工作台随可用窗口伸展。
- 主题令牌：纸面 #F7F6F1 / #191B19，表面 #FFFDF8 / #212521，次表面 #EFEEE7 / #292E29，主墨 #202822 / #E8ECE5，主色 #204D3C / #A8C9AD。黄铜只做书签与关键段落标记；普通文本 AA ≥ 4.5:1，状态保留文案及形状。墨绿仍表示推荐/成功，蓝为来源，暖橙为注意，红为风险或错误。运行值以 web/academy/theme.css 为准。
- 导航图标按 24 单位图形、18–21px 展示，统一圆端线；品牌用马头负形及翻开的书页。深浅均有聚焦、悬停、按下、禁用和选中。按钮约 38px 高，小号 31px，触发后明确忙碌、失败或完成，避免无意义动效。
- 棋盘正方，格内分离坐标、底色、上步、选中、落点/吃子、将军、棋子、箭头与批注。训练时棋盘专注；分析时保持操作栏位置，变化树允许内部滚动。分栏默认左 48%，30–70% 范围，键盘调节和归位。
- 按钮 130ms、菜单 160ms、折叠 200ms，快速操作可中断，尊重减少动效。对话内容与输入分区，主动上翻不强拉；长证据和错误允许按需查看；不添加虚构助手消息。
- CSS、图标、棋子和交互模块独立组织。保持 web/、独立教程和 PyInstaller 的同源静态路径。所有 UI 偏好仅存本机；不会写回学习记录。
