# 第二阶段采集器

构建使用 GameDate/step1 的采集源码和本机 CharaStudio 程序集。编译器只调整临时构建副本中三个序列化工具的可见性。构建输出放在游戏安装目录之外。

~~~powershell
$calibration = 'D:\Code\KKAI\GameDate\calibration'
$build = Join-Path ([IO.Path]::GetTempPath()) 'KKAI-Calibration'
& (Join-Path $calibration 'collector\Build-Calibration.ps1') -OutputDirectory $build
~~~

在 Studio 选中同一实例与已有姿态，确认 FK/IK 均关闭。打开已有 Runtime Unity Editor 的 C# REPL。替换第一段路径为构建 DLL 的完整路径。RunControlled 会依次移动角色根、启用 FK/IK 并改变控制器，运行前需得到场景负责人的授权。协程在 GameDate/calibration/.staging 下创建一个新会话，完成后生成 ready。运行期间保持角色选中。

~~~csharp
runCoroutine((System.Collections.IEnumerator)System.Reflection.Assembly.LoadFrom(@"<DLL 的完整路径>").GetType("KkaiCalibrationCapture").GetMethod("RunControlled").Invoke(null, new object[] { @"D:\Code\KKAI\GameDate\calibration\.staging" }));
~~~

同一程序集的 CapturePair 入口只读取基准和间隔 45 帧的重复基准。RunControlled 使用每次动作前记录的引导参数恢复输入，并对最终状态再做帧末采样。

通过 Python 3.10 或更新版本发布和校验。发布脚本会以完成的会话替换目标目录中的相同交付名称，复测建议使用 GameDate 下独立输出目录并预先创建其 .staging 子目录。--gated-session 可附加首次分组未打开的实测反例。

~~~powershell
python "$calibration\collector\publish_controlled.py" "$calibration\.staging\<已完成会话>" "$calibration"
python 'D:\Code\KKAI\GameDate\step1\collector\validate_capture.py' "$calibration"
~~~

程序集通过现有 REPL 加载到当前进程，无安装项。退出 Studio 后可移除外部构建产物。档案中的原始 JSON 与截图可直接阅读，离线校验和重新编译需要同项目 step1 中的原采集源码及校验器。

