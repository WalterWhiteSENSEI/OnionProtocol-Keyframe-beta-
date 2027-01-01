package desktop

import (
	"context"
	"errors"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
)

// Same native order as Studio's listIKTarget (批采定位.cs), independent of tree order.
var kkFullBodyBones = [...]string{
	"cf_j_hips",
	"cf_j_arm00_L", "cf_j_forearm01_L", "cf_j_hand_L",
	"cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R",
	"cf_j_thigh00_L", "cf_j_leg01_L", "cf_j_leg03_L",
	"cf_j_thigh00_R", "cf_j_leg01_R", "cf_j_leg03_R",
}

type kkFullBodyRequest struct {
	Pose  [][]float64 `json:"pose"`
	Left  []float64   `json:"left"`
	Right []float64   `json:"right"`
	Turn  float64     `json:"turn"`
	Drop  float64     `json:"drop"`
}

type kkFullBodyTrack struct {
	Index int           `json:"index"`
	Bone  string        `json:"bone"`
	Start [3]float64    `json:"start"`
	Delta [5][3]float64 `json:"delta"`
}

type kkFullBodyResidual struct {
	Time    float64 `json:"time"`
	BeforeU float64 `json:"beforeU"`
	WristU  float64 `json:"wristU"`
	AnkleU  float64 `json:"ankleU"`
}

type kkFullBodyDraft struct {
	Request   kkFullBodyRequest     `json:"request"`
	Times     [5]float64            `json:"times"`
	Curve     string                `json:"curve"`
	Tracks    [13]kkFullBodyTrack   `json:"tracks"`
	Residuals [3]kkFullBodyResidual `json:"residuals"`
	ElapsedMs int64                 `json:"elapsedMs"`
}

func (in kkFullBodyRequest) solverInput() (string, error) {
	if len(in.Pose) != len(kkFullBodyBones) {
		return "", errors.New("pose 需要 13 个 IK 目标世界坐标")
	}
	valid := func(v []float64, limit float64) bool {
		return len(v) == 3 && math.Hypot(math.Hypot(v[0], v[1]), v[2]) <= limit
	}
	if !valid(in.Left, 4) || !valid(in.Right, 4) || !(math.Abs(in.Turn) <= 60 && in.Drop >= 0 && in.Drop <= .4) {
		return "", errors.New("双腕各需三维目标，长度不超过 4 倍臂长，转身 ±60 度，下沉 0 至 0.4 倍腿长")
	}
	var text strings.Builder
	for i, v := range in.Pose {
		if !valid(v, math.Nextafter(1e5, 0)) {
			return "", fmt.Errorf("pose[%d] 需要长度小于 100000 的有限三维坐标", i)
		}
		fmt.Fprintf(&text, "%.17g %.17g %.17g\n", v[0], v[1], v[2])
	}
	text.WriteString("draft")
	for _, v := range [][]float64{in.Left, in.Right} {
		fmt.Fprintf(&text, " %.17g %.17g %.17g", v[0], v[1], v[2])
	}
	fmt.Fprintf(&text, " %.17g %.17g\n", in.Turn, in.Drop)
	return text.String(), nil
}

// Each native sample has three residuals followed by thirteen XYZ offsets.
// The first and last keys are zero deltas, matching 全身求解.py and 批采原生求解.cs.
func (in kkFullBodyRequest) readSolution(reply []byte) (*kkFullBodyDraft, error) {
	draft := &kkFullBodyDraft{Request: in, Curve: "smoothstep", Times: [5]float64{0, .5, 1, 1.5, 2}}
	fields := strings.Fields(string(reply))
	const width = 3 + 3*len(kkFullBodyBones)
	if len(fields) != 1+width*len(draft.Residuals) || fields[0] != "draft" {
		return nil, errors.New("全身求解器返回的标识或字段数不符")
	}
	for i, bone := range kkFullBodyBones {
		draft.Tracks[i] = kkFullBodyTrack{Index: i, Bone: bone, Start: [3]float64(in.Pose[i])}
	}
	for sample := range draft.Residuals {
		var values [width]float64
		for j := range values {
			x, err := strconv.ParseFloat(fields[1+sample*width+j], 64)
			if err != nil || math.IsNaN(x) || math.IsInf(x, 0) {
				return nil, errors.New("全身求解器返回非有限坐标或残差")
			}
			values[j] = x
		}
		if values[0] < 0 || values[1] < 0 || values[2] < 0 || values[2] > 1e-5 {
			return nil, errors.New("全身求解器返回负残差或支撑踝超出范围")
		}
		draft.Residuals[sample] = kkFullBodyResidual{draft.Times[sample+1], values[0], values[1], values[2]}
		for i := range draft.Tracks {
			draft.Tracks[i].Delta[sample+1] = [3]float64(values[3+3*i:])
		}
	}
	return draft, nil
}

func kkSolveFullBody(ctx context.Context, in kkFullBodyRequest) (any, error) {
	input, err := in.solverInput()
	if err != nil {
		return nil, err
	}
	exe, err := os.Executable()
	if err != nil {
		return nil, err
	}
	path := filepath.Join(filepath.Dir(exe), "kkai-fullbody.exe")
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() {
		return nil, errors.New("请将 kkai-fullbody.exe 放在桌面程序同一目录")
	}
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, path)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	cmd.Stdin = strings.NewReader(input)
	started := time.Now()
	reply, err := cmd.Output()
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}
	if err != nil {
		var failure *exec.ExitError
		if errors.As(err, &failure) && failure.ExitCode() == 6 {
			return nil, errors.New("骨长或目标无效，或双脚无法保持支撑")
		}
		return nil, fmt.Errorf("全身求解失败: %w", err)
	}
	draft, err := in.readSolution(reply)
	if err != nil {
		return nil, err
	}
	draft.ElapsedMs = time.Since(started).Milliseconds()
	return draft, nil
}
