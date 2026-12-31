# CharaStudio 只读导出

入口是现有 Runtime Unity Editor 6.3.2 的 C# REPL。KkaiReadOnlyCapture 是一次性协程入口，构建产物放在游戏目录外。采集范围为选中的角色以及该角色上的 Dynamic Bone 和 Cloth 登记引用。代码以读取 Transform、组件和版本信息为主，四个 JSON 只写入传入的 GameDate 目录。首次导出检测到任一同名交付文件时会停止，以保护已有采集。

## 编译

在 PowerShell 中执行，使用本机 .NET SDK 的 Roslyn 和 CharaStudio 安装内的托管程序集。游戏目录变动时传入 -GameRoot。

~~~powershell
$captureBuild = Join-Path ([IO.Path]::GetTempPath()) 'KKAI-ReadOnlyCapture'
& 'D:\Code\KKAI\GameDate\collector\Build-Capture.ps1' -OutputDirectory $captureBuild
~~~

## 在 Studio 中运行

1. 获授权后用游戏目录的 StartCharaStudioNoVR.bat 启动。加载并选中一个获授权的角色，等场景与动画初始化。首帧记录当前姿态。
2. F12 打开 Runtime Unity Editor，进入 C# REPL。输入下方单行。将第一段路径替换为编译所打印的 KkaiReadOnlyCapture.dll 完整路径。按 Enter 执行。
3. 在 Unity 日志中查看 [KKAI] Initial snapshot exported.，或查看 [KKAI] Capture failed 的原因。若角色加载未完成或没有准确选中一个角色，在修正后重试。
4. 在 PowerShell 中运行校验。校验结果输出到终端。

~~~csharp
runCoroutine((System.Collections.IEnumerator)System.Reflection.Assembly.LoadFrom(@"<DLL 的完整路径>").GetType("KkaiReadOnlyCapture").GetMethod("Capture").Invoke(null, new object[] { @"D:\Code\KKAI\GameDate" }));
~~~

~~~powershell
python 'D:\Code\KKAI\GameDate\collector\validate_capture.py' 'D:\Code\KKAI\GameDate'
~~~

校验脚本需要 Python 3.10 或更高版本。示例路径中的游戏或项目目录变动时，使用对应实际路径。

## 停用

采集协程执行一次后结束。退出 Studio 后即可删除游戏目录外构建的 KkaiReadOnlyCapture.dll。程序集随 Studio 进程退出释放。源码和证据保留在 GameDate，无插件安装项或启动项需要卸载。

