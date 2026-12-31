# 第三阶段采集器

## 构建与一次性执行

在 PowerShell 编译，使用原阶段源码和实际游戏程序集。构建目录应位于游戏目录外。已有程序集不需要安装到 BepInEx。

~~~powershell
$next = 'D:\Code\KKAI\GameDate\calibration_next'
$build = Join-Path ([IO.Path]::GetTempPath()) 'KKAI-CalibrationNext'
& "$next\collector\Build-Next.ps1" -OutputDirectory $build
~~~

在 Studio 选中一个已加载角色，FK 和 IK 均关闭，且没有独立附挂 Studio 对象。打开现有 Runtime Unity Editor 的 C# REPL。把第一段替换为编译所得 DLL 的完整路径，第二段应指向本阶段暂存目录。这个已经在游戏中运行的入口会在内存中创建一个副本，采样结束后移除副本并恢复原选中状态。

~~~csharp
runCoroutine((System.Collections.IEnumerator)System.Reflection.Assembly.LoadFrom(@"<完整DLL路径>").GetType("KkaiCalibrationCapture").GetMethod("RunNext").Invoke(null, new object[] { @"D:\Code\KKAI\GameDate\calibration_next\.staging" }));
~~~

实际右手 IK 的一次性写入与读回逻辑见 KkaiCalibrationNext.cs 的 IkTrial。用副本上已启用的右手 GuideObject 和求解器，先保存原始 ChangeAmount.pos。以当前目标世界位置加小位移得到目标点，按以下规则转换，再在主线程写入。等待 45 个 Update 周期和帧末采样，分别读取 guide.transformTarget.position、ik.targetObject.position 和 ik.boneObject.position。实际代码在 finally 写回之前的控制值，再等 45 帧核对引导位置。求解手腕在该等待后仍可能存在偏差，恢复检查需要独立读取。

~~~csharp
var parent = guide.parent && guide.nonconnect ? guide.parent : guide.transformTarget.parent;
var requested = parent ? parent.InverseTransformPoint(desiredWorldPoint) : desiredWorldPoint;
guide.changeAmount.pos = requested;
~~~

## 发布和校验

等待暂存会话目录出现 ready。指定会话所在目录和独立输出目录。发布器沿用 GameDate/step1 的校验器，验证附加矩阵、旋转顺序、控制输入、目标映射和恢复读数。复测使用独立目录，避免覆盖现有批次。

~~~powershell
python "$next\collector\publish_next.py" "$next\.staging\<完整会话ID>" "$next"
python 'D:\Code\KKAI\GameDate\step1\collector\validate_capture.py' "$next"
~~~

Inspect-Controls.ps1 可重导出本机 FK、GuideObject 与 Quaternion.Euler 的托管指令。DLL 随 Studio 退出而卸载。

