# Third-party notices

Third-party code retains its own copyright and license. Qt/PySide6 is dynamically linked in the Windows distribution. You may replace compatible Qt shared libraries; consult the LGPL terms included below. No PCL code or PCL artwork is included. Minecraft Wiki images are listed separately below.

| Package | Version | License |
|---|---|---|
| PySide6-Fluent-Widgets | 1.11.3 | GPLv3 |
| PySideSix-Frameless-Window | 0.8.2 | LGPLv3 |
| darkdetect | 0.8.0 | BSD-3-Clause |
| pywin32 | 312 | PSF |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| PySide6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| PySide6_Essentials | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| PySide6_Addons | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| minecraft-launcher-lib | 8.0 | BSD-2-Clause |
| requests | 2.34.2 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| certifi | 2026.10.23 | MPL-2.0 |
| charset-normalizer | 3.5.2 | MIT |
| idna | 3.20 | BSD-3-Clause |

Sources and documentation:

- Qt / PySide6: https://code.qt.io/cgit/pyside/pyside-setup.git/ and https://www.qt.io/licensing/open-source-lgpl-obligations
- Minecraft launcher library: https://codeberg.org/JakobDev/minecraft-launcher-lib
- Requests: https://github.com/psf/requests
- Python runtime: https://www.python.org/ (Python Software Foundation License; bundled in _internal/python3*.dll)

PyInstaller bootloader exception permits bundling applications under their own license: https://pyinstaller.org/en/stable/license.html

The QFluentWidgets GUI distribution is provided with source under GPL-3.0. Upstream: https://github.com/zhiyiYo/PyQt-Fluent-Widgets/tree/PySide6 . Copyright zhiyiYo and contributors. No Pro components are included.

Qt Multimedia bundles FFmpeg shared libraries. Sources and license information: https://ffmpeg.org/legal.html and https://github.com/FFmpeg/FFmpeg .

## 0.3.1 Qt 图像后端

源码当前不依赖 NumPy、SciPy、Pillow 或 colorthief。QFluentWidgets 可选图像模块由本项目独立 Qt 适配提供，不复制上游图像算法，也不改动已安装的第三方文件；真实 FluentWindow/控件仍来自 PySide6-Fluent-Widgets 1.11.3。


## Minecraft Wiki 游戏图示（0.5.2）

lantern/data/wiki/grass-block.png 与 crafting-table.png 下载自 Minecraft Wiki 的相应文件页，完整网址、原始图片地址及 SHA-256 记录在同目录 SOURCES.json。图像是 Minecraft 游戏美术，版权归 Mojang / Microsoft；其权利与项目程序代码的 GPL-3.0 许可分开，不宣称将游戏美术重新授权为 GPL。使用条件与作者信息请查对应 Wiki 文件页。没有使用 PCL 的美术资源。

运行时的资源项目封面来自 Modrinth / CurseForge API 返回的项目图标地址，版权归对应作者。源码包不包含下载缓存，预览截图仅展示应用运行效果。项目网页按钮可打开原始项目页。


## MC百科（0.5.3 元数据与运行时图片）

中文检索及备用图片读取 MC百科公开页面 https://search.mcmod.cn/s 和 https://www.mcmod.cn/class/{id}.html 。匹配记录保留对应 mcmod_url，界面提供 MC百科入口。常用条目定位参考公开页面：钠 2785、机械动力 2021、JEI 459、Fabric API 3124、暮色森林 61、应用能源2 260；不内置百科介绍正文或其完整数据库。运行时图片缓存不包含在源码包中，封面权利归原权利人，百科署名及使用条件见对应条目；其内容未重新许可为本项目的 GPL 程序代码。MC百科公共编辑内容许可见其网站说明。


0.5.6：应用窗口图标、标题栏图标以及 lantern/data/app.ico 均由已打包的 wiki/grass-block.png 生成，沿用该 Minecraft 素材的来源与版权说明；ICO 尺寸转换由 Qt 实现，不包含 PCL 图标。


## 0.5.9 资源详情与封面复现

资源文件元数据遵循 [Modrinth API](https://docs.modrinth.com/api/) 和 [CurseForge REST API](https://docs.curseforge.com/rest-api/) 的项目与文件字段。截图中的 Sodium 资料来自其公共 API，Cobblemon SMP 资料与封面来自 [项目 1360926](https://www.curseforge.com/minecraft/modpacks/complex-cobblemon)。运行时封面原地址为 https://media.forgecdn.net/avatars/1497/387/638972731634654794.webp 。不将这些第三方项目的图标、描述或 API 数据重新许可为 GPL；包内只有应用预览截图，没有原始封面或元数据缓存。作者限制第三方下载时保留网页获取方式。


## 0.6.0 本地模组与导出

本地 Mod 列表从用户自己的 JAR 中读取图标与元数据，相关权利仍属于模组作者；发行包没有捆绑这些模组。界面预览中的“示例模组”是临时测试文件，只用于展示本项目界面，测试图标沿用已注明来源的草方块。

“附带启动器”导出的是本项目源码、静态支持文件、依赖清单、GPL 许可及本声明，不包含 PCL 程序。Minecraft 美术仍适用上文独立权利声明。导出的游戏资源是否适合重新分发由资源本身的许可决定。
