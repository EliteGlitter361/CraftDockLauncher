<!-- Current independent implementation: 0.6.2 -->

0.6.2 更新：仅参考 PCL 使用的公开 BMCLAPI NeoForge 地址，独立实现元数据适配与 Python 客户端安装输入下载；没有复制 PCL 安装实现。整合包缺失地址通过项目网页补充并校验，不猜测 CDN 地址。实际构建 Windows 程序并记录完整体积与内存，没有以入口 EXE 大小代替总占用。

0.6.1 更新：修复返回来源与侧栏回调参数，页面动画直接使用 QFluentWidgets 已安装版本中的原生 DrillIn / Entrance 组件，无复制 PCL 或参考示例的动画实现。页面目标状态与动画完成时刻分开管理，支持无动画。

0.6.0 更新：根据参考截图独立实现四栏版本设置，使用原生 Fluent 导航、卡片、选项卡和信息条。移除版本选择页的管理下拉框，将原操作整合进概览；配置按目录与版本隔离。导出为标准 mrpack，可附带本项目源码，不包含 PCL 程序、认证信息或私有实现。版本名修改为独立显示名称，不改写游戏版本 ID。

0.5.9 更新：独立实现资源详情、游戏与加载器筛选、文件选择、文件夹版本页和兼容性目录路由。使用 Modrinth / CurseForge 公共 API 的具体文件 ID，保留作者下载限制；界面通过原生 Fluent 控件完成，没有复制 PCL 页面代码、像素或私有服务。修复大于 2 MiB 的 WebP 封面。

0.5.8 更新：根据参考截图独立实现页内安装选择布局，采用原生 Fluent 卡片、版本列表、输入显示与按钮，保留既有单加载器安装后端；没有复制 PCL 页面代码或像素资源。修复 Qt 网络回复关闭后读取警告。

0.5.7 更新：修复最大化时顶部卡片参与空间分配造成的位移，安装对话框自动查询加载器兼容版本并排除过期响应，固定选项使用原生不可输入 ComboBox。没有引入 PCL 源码或私有服务。

0.5.6 更新：修复启动动画后的原生窗体尺寸覆盖及头像隐藏，草方块用于应用图标与多尺寸 ICO，启动期间使用普通箭头光标。素材来源见 lantern/data/wiki/SOURCES.json。

0.5.5 更新：居中分页、统一中英文名称、精简加载卡、草方块启动动画，以及启动控件父子关系导致的闪窗修复。上述变更未复制 PCL 源码或资源；草方块来源继续见 lantern/data/wiki/SOURCES.json。

# PCL 源码核对与实现对照

参考文件：用户提供的 `PCL-main.zip`。
归档 SHA-256：`fb1a4900b3134d77c24b51f59d111af5c8f2491de2778d61e930277de334cbf0`。

已检查源码树、下载地址与公开页面/设置入口，未运行归档中的安装包或脚本。仅把其功能入口作为核对资料；实现使用独立 Python 代码、启动库和服务提供者公开接口。参考源码作者：龙腾猫跃及 PCL 贡献者；原仓库 https://github.com/Meloong-Git/PCL。

**此表区分已实现、已接入和未覆盖项；当前版本仍不保证 PCL 全部冷门选项、私有服务与细节行为完全兼容；缺失的子模块已使用独立实现补充常见功能。**

## 源码包边界

`.gitmodules` 声明了 `MeloongCore`，本压缩包未附其源码。归档没有 Git 提交信息，因此也无法确认该 zip 与用户最初的 EXE 2.13.1.1 是否完全同一版本。此处按上传的源码包核对，不把它当作 EXE 的精确反编译结果。

## 功能对照

| 范围 | PCL 参考位置 | 本项目状态 | 说明 |
|---|---|---|---|
| 原版、快照、远古版本 | Modules/Minecraft/ModDownload.vb；PageDownloadInstall.xaml | 已有并增强 | 统一源策略、断点、并发、限速、校验 |
| Java、本体、库、assets、natives 补全 | ModJava.vb；ModMinecraft.vb；ModDownload.vb | 已实现统一下载链路 | 安装后自动补齐 Java；启动前可校验；Java 可单独安装 |
| BMCLAPI / 官方源 | ModDownload.vb；PageSetupSystem.xaml | 已实现 | 镜像优先 / 官方优先 / 仅官方；可配置兼容 API 根地址 |
| MCIM / Modrinth / CurseForge | ResourceSearcher.vb；ResourceVersion.vb | 已接入并实测搜索 | 正式文件下载受作者和官方 API 授权限制 |
| Fabric / Forge / NeoForge / Quilt | ModDownloadLib.vb；PageDownloadInstall.xaml | 已接入 | 通过启动库执行对应安装及补全；并非全部版本组合都已验收 |
| OptiFine | ModDownloadLib.vb | 新增自动安装路径 | 下载原版安装器、独立 Java 桥调用 doInstall、安装后补全；完整流程待验收 |
| LiteLoader | ModDownload.vb | 新增 | 公共元数据、MD5 验证、继承版本 JSON、LaunchWrapper 与依赖补全；旧版本兼容待验收 |
| 资源类型：模组、整合包、材质、光影、数据包 | PageDownload/Resource/*.xaml | 新增完整类型入口 | 数据包要求选择含 level.dat 的世界；光影仍需游戏支持组件 |
| 整合包导入与导出 | ModModpack.vb；PageInstanceExport.xaml | 新增 | mrpack、CurseForge、MultiMC/Prism、HMCL、目录型 ZIP；标准 mrpack 导出 |
| 多账户、离线、微软 | PageLoginLegacy.xaml；PageLoginMs.xaml | 已有并保留 | 微软使用自己的 Client ID；未借用 PCL 凭据 |
| 第三方 Authlib-injector | PageLoginAuth.xaml | 新增 | HTTPS Yggdrasil、角色选择、刷新、Agent 自动下载及预取元数据 |
| 统一通行证 Nide 专有认证 | PageLoginNide.xaml | 新增独立实现 | 32 位服务器 ID、认证刷新、专有 Agent 下载与 jarHash 校验；待真实账户验收 |
| 正版皮肤与披风 | MySkin.xaml.vb；PageLoginMsSkin.xaml | 新增接口与界面 | 上传、重置、拥有披风切换和隐藏；需要真实用户授权后验收 |
| 离线皮肤 | PageSetupLaunch.xaml | 新增资源包生成 | 本地资源替换，版本兼容有限；不等同于皮肤服务器或完整 3D 预览 |
| 版本设置、隔离、实例目录 | PageInstanceSetup.xaml；PageSelect*.xaml | 已有并增强 | 全局 / 版本高级覆盖，游戏目录列表，实例显示名 |
| 本地模组信息、依赖、禁用与更新 | PageInstanceMod.xaml | 新增元数据与哈希更新 | 解析 Fabric/Quilt/Forge 元数据；更新检查当前以 Modrinth 哈希匹配 |
| 任务、暂停/取消、恢复 | PageSpeed*.xaml | 新增队列与断点 | 任务级顺序队列，任务内并发；取消保留断点，队列可持久保存 |
| 高级启动 | PageSetupLaunch.xaml；PageInstanceSetup.xaml | 扩展 | 自动内存、GC、参数、全屏/最大化、标题、优先级、显卡偏好、命令与等待、可见性、服务器直连 |
| 外观、背景、音乐 | PageSetupUI.xaml | 新增常用部分 | QFluentWidgets、本地图片、音频、主题色和独立 JSON 主页；不执行 PCL XAML 脚本 |
| 日志、诊断与帮助 | ModCrash.vb；PageOtherHelp.xaml | 已有并增强 | 常见诊断、日志导出、内置帮助；未移植 PCL 全部崩溃规则与远程帮助库 |
| 自更新、PCL 服务端、赞助解锁 | PageSetupSystem.xaml；PageOtherAbout.xaml | 独立更新检查和下载校验 | 使用自定义 HTTPS 更新清单；不复制 PCL 的私有服务或赞助系统 |
| 百宝箱、隐藏彩蛋及细节行为 | PageOtherTest.xaml 等 | 未对齐 | 不计入本次已完成列表 |
| 联机 / 隧道 / 大厅 | PageLink；PageSetupLink | 按用户要求排除 | 高级页连接已有游戏服务器不属于联机大厅 |

## 可见页面清单

下列是源归档实际包含的 XAML 页面/控件文件名，用于复查范围；不是自动宣称全部已移植。

- `Pages/PageDownload/PageDownloadInstall.xaml`
- `Pages/PageDownload/PageDownloadLeft.xaml`
- `Pages/PageDownload/Resource/MyResourceItem.xaml`
- `Pages/PageDownload/Resource/PageDownloadCompDetail.xaml`
- `Pages/PageDownload/Resource/PageDownloadDataPack.xaml`
- `Pages/PageDownload/Resource/PageDownloadMod.xaml`
- `Pages/PageDownload/Resource/PageDownloadPack.xaml`
- `Pages/PageDownload/Resource/PageDownloadResourcePack.xaml`
- `Pages/PageDownload/Resource/PageDownloadShader.xaml`
- `Pages/PageDownload/Resource/PageResource.xaml`
- `Pages/PageInstance/MyLocalModItem.xaml`
- `Pages/PageInstance/PageInstanceExport.xaml`
- `Pages/PageInstance/PageInstanceLeft.xaml`
- `Pages/PageInstance/PageInstanceMod.xaml`
- `Pages/PageInstance/PageInstanceModDisabled.xaml`
- `Pages/PageInstance/PageInstanceOverall.xaml`
- `Pages/PageInstance/PageInstanceSetup.xaml`
- `Pages/PageLaunch/MyMsgLogin.xaml`
- `Pages/PageLaunch/MySkin.xaml`
- `Pages/PageLaunch/PageLaunchLeft.xaml`
- `Pages/PageLaunch/PageLaunchRight.xaml`
- `Pages/PageLaunch/PageLoginAuth.xaml`
- `Pages/PageLaunch/PageLoginAuthSkin.xaml`
- `Pages/PageLaunch/PageLoginLegacy.xaml`
- `Pages/PageLaunch/PageLoginMs.xaml`
- `Pages/PageLaunch/PageLoginMsSkin.xaml`
- `Pages/PageLaunch/PageLoginNide.xaml`
- `Pages/PageLaunch/PageLoginNideSkin.xaml`
- `Pages/PageLink/PageLinkMain.xaml`
- `Pages/PageOther/PageOtherAbout.xaml`
- `Pages/PageOther/PageOtherHelp.xaml`
- `Pages/PageOther/PageOtherHelpDetail.xaml`
- `Pages/PageOther/PageOtherLeft.xaml`
- `Pages/PageOther/PageOtherTest.xaml`
- `Pages/PageSelectLeft.xaml`
- `Pages/PageSelectRight.xaml`
- `Pages/PageSetup/PageSetupLaunch.xaml`
- `Pages/PageSetup/PageSetupLeft.xaml`
- `Pages/PageSetup/PageSetupLink.xaml`
- `Pages/PageSetup/PageSetupSystem.xaml`
- `Pages/PageSetup/PageSetupUI.xaml`
- `Pages/PageSpeedLeft.xaml`
- `Pages/PageSpeedRight.xaml`

## 下载源核对

游戏元数据/本体/Java/运行库主要映射到 BMCLAPI，社区资源映射到 MCIM。BMCLAPI 会将文件分发至不同 OpenBMCLAPI 节点；节点地址不是可以互换的 API 根地址。PCL 赞助文件分发地址也不能直接作为通用游戏下载源。没有添加已失效的 MCBBS 等地址作为虚假的可用镜像。

公开接口依据：

- BMCLAPI：https://bmclapidoc.bangbang93.com/
- MCIM：https://www.mcimirror.top/
- CurseForge：https://docs.curseforge.com/rest-api/
- Modrinth：https://docs.modrinth.com/
- Authlib-injector：https://authlib.angelic.industries/

## 参考许可

用户提供归档的 `LICENCE` 为 PCL 自有的分发有限许可和合理使用指南，不是 MIT。该许可没有被本项目许可覆盖。原文件仅作为参考资料保存在 SOURCE_REFERENCE/PCL-LICENCE.txt；原 MIT 声明保留于 LICENSE-MIT-ORIGINAL；采用 QFluentWidgets 的组合发行使用 GPL-3.0。未把 PCL 的 VB/XAML/C# 实现、资源或二进制移植到本项目。


## 0.3.0 独立补充

采用真实 QFluentWidgets 1.11.3 FluentWindow 和控件；新增独立主页编辑/导入/导出、更新清单校验与更新文件下载、统一通行证专用 Agent 路径。没有把源码子模块缺失作为停止实现的理由。账号和私有服务仍需实际配置后验证。

0.3.1 补充：界面仍为 PySide6 + QFluentWidgets；可选图像模糊改为独立 Qt 实现，取消 NumPy/SciPy/Pillow 运行依赖，游戏功能范围不变。

0.3.3 界面：参考 FormMain 与 PageLaunchLeft 的顶部主导航、左右布局和底部启动区组织方式，独立编写 Qt 布局；没有移植其 XAML、SVG 路径、字体或图像。顶部四组与 12 个原有功能页建立真实路由。

0.4.0 界面：按用户提供的下载侧栏截图，将原版游戏和五类社区资源拆分为独立浏览页面，使用本地 Qt 绘制图标；不复制截图像素或 PCL 素材。五类页面独立维护筛选/分页/结果，复用既有安装和依赖处理。

0.4.1：根据用户要求，标题栏改为原生 FluentTitleBar，主导航 Pivot，侧栏 NavigationInterface；布局继续独立实现，不复制 PCL 控件。下载分类和安装逻辑保持。


## 0.5.0 截图参考更新

本轮依照用户提供的九张截图调整首页、分类下载、设置和帮助的布局层级；继续使用 QFluentWidgets 原生标题栏、Pivot、侧栏与常用控件。新增本地帮助、关于和工具页，合并搜索 Modrinth / CurseForge，设置控件连接实际配置。没有从截图或 PCL 项目复制像素头像、游戏图标、字体、XAML 或绘制代码，没有伪造 PCL 私有投票、反馈服务。愚人节分类依据公开版本 ID 维护，不保证自动识别未来特殊版本。


## 0.5.2 图片与搜索状态

资源列表显示 Modrinth / CurseForge 返回的项目封面，异步加载并缓存。草方块与工作台图示直接从 Minecraft Wiki 下载，原始文件页及图片 URL、SHA-256 保存在 lantern/data/wiki/SOURCES.json；并非 PCL 的素材。资源行布局与标题栏悬停仍为独立实现，保留原生 QFluentWidgets 控件。搜索使用加载、结果、空状态三个互斥页面，未增加假进度或假封面。


## 0.5.3 中文与补图

独立实现 MC百科公开页面解析、名称候选与图片回退；不使用 PCL 的中文词库或私有接口。下载继续使用既有 Modrinth / CurseForge 提供方及依赖安装链路。卡片修复补充外层布局同帧更新及后续卡片位置回归，之前仅验证高度的结论不能覆盖此位置问题。


## 0.5.4 整合列表与加载卡

将百科相关候选同时查询并合并至可安装的资源列表，按项目标识去重和分页；底部操作移到资源详情卡。检索及普通任务共用原生 Fluent 加载动画与实际进度显示，保留取消操作，移除窗体底部进度条。分页箭头为独立绘制的简单矢量图标，按钮仍使用 QFluentWidgets 原生控件。
