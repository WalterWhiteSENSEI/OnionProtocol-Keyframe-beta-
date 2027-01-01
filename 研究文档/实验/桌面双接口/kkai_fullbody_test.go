package desktop

import (
	"context"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// 第26批 精简/P00/native，第 94414 帧 start 的 13 个 IK 世界目标及 reach_left 请求。
func kkFullBodyExample() kkFullBodyRequest {
	return kkFullBodyRequest{
		Pose: [][]float64{
			{-5.1641833e-09, 0.9806066, 0},
			{-0.09402766, 1.21188736, -0.0203772727},
			{-0.310774982, 1.21188736, -0.029959688},
			{-0.52516216, 1.2118876, -0.0299660973},
			{0.09395378, 1.21188736, -0.0203772727},
			{0.310762674, 1.21188772, -0.0296061169},
			{0.5251498, 1.21188831, -0.0295962039},
			{-0.0712127462, 0.838885844, -0.0142300287},
			{-0.07121284, 0.444473743, -0.0211144555},
			{-0.07121293, 0.0716677755, -0.0341331251},
			{0.07117651, 0.838885844, -0.0142300287},
			{0.07117646, 0.4444723, -0.0211145412},
			{0.0711764, 0.07166584, -0.03413323},
		},
		Left: []float64{-.18, -.22, 1.10}, Right: []float64{.68, -.55, .10}, Turn: -12, Drop: .025,
	}
}

func TestKKAIFullBodyInput(t *testing.T) {
	for _, mutate := range []func(*kkFullBodyRequest){
		func(r *kkFullBodyRequest) { r.Pose = r.Pose[:12] },
		func(r *kkFullBodyRequest) { r.Pose[2] = append(r.Pose[2], 0) },
		func(r *kkFullBodyRequest) { r.Pose[3][1] = math.NaN() },
		func(r *kkFullBodyRequest) { r.Pose[0][0] = 1e5 },
		func(r *kkFullBodyRequest) { r.Left = nil },
		func(r *kkFullBodyRequest) { r.Right = []float64{3, 3, 0} },
		func(r *kkFullBodyRequest) { r.Turn = -61 },
		func(r *kkFullBodyRequest) { r.Drop = math.Inf(1) },
	} {
		request := kkFullBodyExample()
		mutate(&request)
		if _, err := request.solverInput(); err == nil {
			t.Fatalf("accepted invalid request: %+v", request)
		}
	}
}

func TestKKAIFullBodyWire(t *testing.T) {
	request := kkFullBodyExample()
	var fields = []string{"draft"}
	for k := 0; k < 3; k++ {
		fields = append(fields, "0.2", "0.1", "0")
		for j := 0; j < 39; j++ {
			fields = append(fields, fmt.Sprint(k*39+j))
		}
	}
	reply := strings.Join(fields, " ")
	result, err := request.readSolution([]byte(reply))
	if err != nil {
		t.Fatal(err)
	}
	for i, tr := range result.Tracks {
		if tr.Index != i || tr.Start != [3]float64(request.Pose[i]) || tr.Delta[0] != [3]float64{} || tr.Delta[4] != tr.Delta[0] {
			t.Fatalf("track %d: %+v", i, tr)
		}
		for k, r := range result.Residuals {
			if r.Time != float64(k+1)/2 || r.BeforeU != .2 || r.WristU != .1 || r.AnkleU != 0 {
				t.Fatal(r)
			}
			for axis, x := range tr.Delta[k+1] {
				if x != float64(k*39+3*i+axis) {
					t.Fatalf("sample %d track %d axis %d: %g", k, i, axis, x)
				}
			}
		}
	}
	for _, bad := range []string{reply + " 0", reply[:strings.LastIndex(reply, " ")],
		strings.Replace(reply, "draft", "wrong", 1), strings.Replace(reply, "0.2", "-1", 1),
		strings.Replace(reply, "0.1 0", "0.1 0.001", 1), strings.Replace(reply, "116", "NaN", 1)} {
		if _, err := request.readSolution([]byte(bad)); err == nil {
			t.Fatal("accepted malformed solver reply")
		}
	}
}

// Run the compiled test executable beside the packaged solver to also exercise the native process.
func TestKKAIFullBodyBridge(t *testing.T) {
	exe, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	request := kkFullBodyExample()
	result, err := kkSolveFullBody(t.Context(), request)
	if _, statErr := os.Stat(filepath.Join(filepath.Dir(exe), "kkai-fullbody.exe")); os.IsNotExist(statErr) {
		if err == nil || !strings.Contains(err.Error(), "kkai-fullbody.exe") {
			t.Fatal("expected missing companion error", err)
		}
		return
	}
	if err != nil {
		t.Fatal(err)
	}
	draft := result.(*kkFullBodyDraft)
	if draft.Residuals[1].WristU > 1e-6 || draft.Residuals[1].BeforeU < .01 {
		t.Fatal(draft.Residuals)
	}
	for _, index := range []int{9, 12} {
		if draft.Tracks[index].Delta != [5][3]float64{} {
			t.Fatal("ankle drift")
		}
	}
	ctx, cancel := context.WithCancel(t.Context())
	cancel()
	if _, err := kkSolveFullBody(ctx, request); !errors.Is(err, context.Canceled) {
		t.Fatal("cancel", err)
	}
	request.Pose[1] = request.Pose[2]
	if _, err := kkSolveFullBody(t.Context(), request); err == nil {
		t.Fatal("accepted collapsed upper arm")
	}
}
