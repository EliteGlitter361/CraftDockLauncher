# BlockVoyager 0.6.4 Windows x64

完整解压，运行 BlockVoyager.exe。保留 _internal 文件夹。

入口 EXE：6,281,137 字节；完整运行目录约 113 MiB（未含 Minecraft / Java）。
上一版普通空白配置启动测得工作集约 223 MiB、私有提交约 160 MiB；本版未重新测量普通启动内存，不承诺与 PCL 相同。

重新打包源码：双击 build.bat，或 PowerShell 使用 .\build.ps1。
整合包缺失地址会自动按哈希查询 Modrinth，并通过 CurseForge / MC 百科关联项目寻找相同文件；不再弹出补充文件窗口。
无法取得相同文件时保存安装进度，在任务状态中显示；重新导入相同包可重试。
整合包导入需选择空文件夹；成功后自动注册并选中版本，游戏内容保持在实例 game 目录。
修复旧卡片销毁后仍执行布局回调的问题，保留上一版 DrillIn 优化。
