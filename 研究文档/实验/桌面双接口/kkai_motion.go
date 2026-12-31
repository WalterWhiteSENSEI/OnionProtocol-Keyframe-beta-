package desktop

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"time"
)

// Timeline stores times, tangents and values as Unity Singles.
func singleText(v float64) string {
	return strconv.FormatFloat(v, 'g', -1, 32)
}

func (run kkStudio) solveBatch(ctx context.Context, rig kkRig, delta, pole, weights []float64) ([][][]float64, error) {
	path := filepath.Join(run.dir, "arm.exe")
	binary, err := os.ReadFile(path)
	if err != nil || kkHash(binary) != run.SHA256["arm.exe"] {
		return nil, errors.New("求解器校验失败")
	}
	var input strings.Builder
	for _, vec := range [][]float64{rig.Upper[:], rig.Lower[:], pole} {
		for _, v := range vec {
			fmt.Fprintf(&input, "%.17g ", v)
		}
	}
	mode := "--spatial"
	var origin [3]float64
	for j := range origin {
		origin[j] = rig.Upper[j] + rig.Lower[j]
	}
	if len(rig.Initial) > 0 {
		if len(rig.Initial) != 2 {
			return nil, errors.New("起姿旋转不完整")
		}
		mode = "--posed"
		for _, q := range rig.Initial {
			for _, v := range q {
				fmt.Fprintf(&input, "%.17g ", v)
			}
		}
		// The neutral reference is the sum of the local offsets. A posed
		// reference is a measured point, so include translation this time.
		local := rig.local(rig.Wrist[:])
		for j := range origin {
			origin[j] = local[j] + rig.Inverse[j][3] - rig.Shoulder[j]
		}
	}
	fmt.Fprintf(&input, "\n%d", len(weights))
	for _, w := range weights {
		for j, d := range delta {
			fmt.Fprintf(&input, " %.17g", origin[j]+w*d)
		}
	}
	input.WriteByte('\n')
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, path, mode)
	cmd.Stdin = strings.NewReader(input.String())
	out, err := cmd.Output()
	fields := strings.Fields(string(out))
	if err != nil || len(fields) != 2+8*len(weights) || fields[0] != "READY" || fields[1] != strconv.Itoa(len(weights)) {
		return nil, errors.New("三维目标不可达、超角限或求解器输出无效")
	}
	poses := make([][][]float64, len(weights))
	for i := range poses {
		poses[i] = make([][]float64, 2)
		for joint := range poses[i] {
			q := make([]float64, 4)
			var norm float64
			for k := range q {
				q[k], err = strconv.ParseFloat(fields[2+i*8+joint*4+k], 64)
				if err != nil {
					return nil, err
				}
				norm += q[k] * q[k]
			}
			if !(math.Abs(norm-1) < 1e-6) {
				return nil, errors.New("求解器旋转无效")
			}
			poses[i][joint] = q
		}
	}
	return poses, nil
}

// Split the original smoothstep without restarting easing at each key.
// Hermite tangents are derivatives in each segment's normalized coordinates.
func motionWeight(t, peak float64) (float64, float64) {
	length := peak
	u := t / peak
	if t > peak {
		length = peak - 1
		u = (t - 1) / length
	}
	return u * u * (3 - 2*u), 6 * u * (1 - u) / length
}

func motionTimes(peak float64, segments int, keys []kkKey) ([]float64, error) {
	times := []float64{0, peak, 1}
	for i := 1; i < segments; i++ {
		u := float64(i) / float64(segments)
		times = append(times, float64(float32(peak*u)), float64(float32(peak+(1-peak)*u)))
	}
	last := -1.0
	for _, k := range keys {
		t, err := strconv.ParseFloat(k.Fields["time"], 32)
		if err != nil || !(t >= 0 && t <= 1 && t > last) {
			return nil, errors.New("原键时刻超界或重复")
		}
		last = t
		times = append(times, t)
	}
	slices.Sort(times)
	times = slices.Compact(times)
	for i := 1; i < len(times); i++ {
		if times[i]-times[i-1] < 1e-5 {
			return nil, errors.New("时刻过近，无法稳定拆分曲线")
		}
	}
	return times, nil
}

func motionCurve(t, next, peak float64) []map[string]string {
	a, da := motionWeight(t, peak)
	b, db := motionWeight(next, peak)
	scale := (next - t) / (b - a)
	return []map[string]string{
		{"time": "0", "value": "0", "inTangent": "0", "outTangent": singleText(da * scale)},
		{"time": "1", "value": "1", "inTangent": singleText(db * scale), "outTangent": "0"},
	}
}

func writeMotionKey(buf *bytes.Buffer, t kkTrack, k kkKey) {
	fmt.Fprintf(buf, `<keyframe time="%s"`, k.Fields["time"])
	for _, ch := range t.Channels {
		fmt.Fprintf(buf, ` %s="%s"`, ch, k.Fields[ch])
	}
	buf.WriteString(">")
	for _, c := range k.Curves {
		fmt.Fprintf(buf, `<curveKeyframe time="%s" value="%s" inTangent="%s" outTangent="%s" />`,
			c["time"], c["value"], c["inTangent"], c["outTangent"])
	}
	buf.WriteString("</keyframe>")
}

// Pan parallel to the image plane. In perspective projection x/(depth*tan(fov/2))
// and y/(depth*tan(fov/2)) must stay constant at the selected wrist.
func (run kkStudio) followOrigins(in kkShot, weights []float64, source map[kkTrackID][]kkKey) ([][]float64, error) {
	camera := run.Camera
	keys := source[kkOrigin]
	if len(keys) < 2 || len(source[kkRotation]) == 0 {
		return nil, errors.New("缺少跟随人物或镜头轨道")
	}
	for _, k := range keys {
		for j, ch := range kkVector {
			v, err := strconv.ParseFloat(k.Fields[ch], 32)
			if err != nil || !(math.Abs(v-camera.Origin[j]) < 1e-5) {
				return nil, errors.New("镜头原点与标定不一致")
			}
		}
	}
	rotations := source[kkRotation]
	for _, k := range rotations[1:] {
		for _, ch := range kkQuaternion {
			if k.Fields[ch] != rotations[0].Fields[ch] {
				return nil, errors.New("跟随要求固定镜头旋转")
			}
		}
	}
	if in.FollowKey == nil {
		// Matched control: keep the same clock, lens and arm keys.
		fixed := make([][]float64, len(weights))
		for i := range fixed {
			fixed[i] = camera.Origin[:]
		}
		return fixed, nil
	}
	index := slices.IndexFunc(run.Rigs, func(r kkRig) bool { return r.Key == *in.FollowKey })
	if index < 0 {
		return nil, errors.New("跟随人物字典键无效")
	}
	wrist := run.Rigs[index].Wrist
	var start, delta [3]float64
	for i, row := range camera.View[:3] {
		start[i] = row[3]
		for j, x := range wrist {
			start[i] += row[j] * x
			delta[i] += row[j] * in.Delta[j]
		}
	}
	if start[2] >= -1e-5 || start[2]+delta[2] >= -1e-5 {
		return nil, errors.New("无法投影镜头后方的目标")
	}
	tangent := math.Tan(camera.FOV * math.Pi / 360)
	origins := make([][]float64, 0, len(weights))
	for _, w := range weights {
		fov := camera.FOV + (in.FOV-camera.FOV)*w
		depthRatio := (start[2] + w*delta[2]) / start[2]
		scale := depthRatio * math.Tan(fov*math.Pi/360) / tangent
		origin := camera.Origin
		// Camera rows 0 and 1 are the world-space right and up axes.
		for i, row := range camera.View[:2] {
			shift := start[i]*(1-scale) + w*delta[i]
			for j := range origin {
				origin[j] += row[j] * shift
			}
		}
		origins = append(origins, origin[:])
	}
	return origins, nil
}

func (run kkStudio) motionDraft(ctx context.Context, s *kkScene, in kkShot) (kkDraft, error) {
	var empty kkDraft
	peak := float64(float32(in.Peak))
	if !(peak > 0 && peak < 1) || in.Segments < 1 || in.Segments > 32 {
		return empty, errors.New("请指定 0 到 1 秒之间的 peak 及每程 1 至 32 段")
	}
	in.Peak = peak
	source, err := s.boundTracks(ctx)
	if err != nil {
		return empty, err
	}
	camera := source[kkFOV]
	if len(camera) < 2 {
		return empty, errors.New("缺少镜头轨")
	}
	cameraTimes, err := motionTimes(peak, 1, camera)
	if err != nil {
		return empty, err
	}
	// Include every original arm time in the shared grid. No original
	// timestamp is dropped when the requested peak moves.
	var allTimes []float64
	var originTail []kkKey
	for id, keys := range source {
		if id == kkFOV || id == kkRotation {
			continue
		}
		if id == kkOrigin {
			// The origin track has a protected tail beyond the edit window.
			end := slices.IndexFunc(keys, func(k kkKey) bool { return k.Fields["time"] == "1" })
			if end < 1 {
				return empty, errors.New("跟随轨缺少结束键")
			}
			originTail, keys = keys[end+1:], keys[:end+1]
		}
		if len(keys) == 0 {
			return empty, errors.New("缺少动作键")
		}
		times, err := motionTimes(peak, in.Segments, keys)
		if err != nil {
			return empty, err
		}
		allTimes = append(allTimes, times...)
	}
	slices.Sort(allTimes)
	allTimes = slices.Compact(allTimes)
	weights := make([]float64, len(allTimes))
	for i, t := range allTimes {
		if i > 0 && t-allTimes[i-1] < 1e-5 {
			return empty, errors.New("肩肘时刻冲突")
		}
		weights[i], _ = motionWeight(t, peak)
	}
	values := map[kkTrackID][][]float64{}
	if run.Camera != nil {
		values[kkOrigin], err = run.followOrigins(in, weights, source)
		if err != nil {
			return empty, err
		}
	}
	for _, rig := range run.Rigs {
		if len(rig.Paths) != 3 {
			return empty, errors.New("骨链路径不完整")
		}
		poses, err := run.solveBatch(ctx, rig, rig.local(in.Delta), rig.local(in.Pole), weights)
		if err != nil {
			return empty, err
		}
		for j, path := range rig.Paths[:2] {
			id := kkTrackID{rig.Key, path}
			if source[id] == nil || values[id] != nil {
				return empty, errors.New("人物或骨链错绑")
			}
			for _, pose := range poses {
				values[id] = append(values[id], pose[j])
			}
		}
	}
	start, err := strconv.ParseFloat(camera[0].Fields["value"], 32)
	if err != nil || !(start >= 20 && start <= 50) {
		return empty, errors.New("镜头起始视角异常")
	}
	if run.Camera != nil && math.Abs(start-run.Camera.FOV) > .001 {
		return empty, errors.New("初始视角与镜头标定不符")
	}
	for _, t := range cameraTimes {
		w, _ := motionWeight(t, peak)
		values[kkFOV] = append(values[kkFOV], []float64{start + (in.FOV-start)*w})
	}
	draft := kkDraft{Source: s.hash, Motion: &in, expected: make(map[kkTrackID][]kkKey)}
	var buf bytes.Buffer
	var cursor int64
	count := 0
	for _, track := range s.tracks {
		id, err := s.trackID(track)
		if err != nil {
			return empty, err
		}
		if id == kkRotation && run.Camera != nil {
			draft.expected[id] = source[id]
			count += len(source[id])
			continue
		}
		times := allTimes
		if id == kkFOV {
			times = cameraTimes
		}
		keys := source[id]
		var tail []kkKey
		if id == kkOrigin {
			tail = originTail
			keys = keys[:len(keys)-len(tail)]
		}
		if len(keys) < 2 || len(values[id]) != len(times) || keys[0].Fields["time"] != "0" || keys[len(keys)-1].Fields["time"] != "1" {
			return empty, errors.New("连续动作要求完整的起止键")
		}
		old := map[float64]kkKey{}
		for _, k := range keys {
			t, _ := strconv.ParseFloat(k.Fields["time"], 32)
			old[t] = k
		}
		// Only the known calibration tracks are rewritten. Preserve the XML
		// envelopes, the initial and final pose, and the final outgoing curve.
		buf.Write(s.raw[cursor:keys[0].start])
		end := bytes.LastIndex(s.raw[track.start:track.end], []byte("</interpolable>"))
		if end < 0 {
			return empty, errors.New("缺少轨道结束标签")
		}
		cursor = track.start + int64(end)
		if len(tail) > 0 {
			cursor = tail[0].start
		}
		for i, t := range times {
			key := kkKey{Index: i, Fields: map[string]string{"time": singleText(t)}}
			prev, exists := old[t]
			change := kkChange{Track: track, Key: i, Time: singleText(t)}
			for j, ch := range track.Channels {
				v := singleText(values[id][i][j])
				if exists {
					change.Before = append(change.Before, prev.Fields[ch])
				}
				if t == 0 || t == 1 {
					v = prev.Fields[ch]
					if _, err := strconv.ParseFloat(v, 32); err != nil {
						return empty, err
					}
				}
				change.After = append(change.After, v)
				key.Fields[ch] = v
			}
			if i+1 < len(times) {
				key.Curves = motionCurve(t, times[i+1], peak)
				if !exists || !slices.Equal(change.Before, change.After) || !sameMotionCurve(prev.Curves, key.Curves) {
					draft.Changes = append(draft.Changes, change)
				}
			} else {
				key.Curves = prev.Curves
			}
			writeMotionKey(&buf, track, key)
			draft.expected[id] = append(draft.expected[id], key)
			count++
		}
		draft.expected[id] = append(draft.expected[id], tail...)
		count += len(tail)
	}
	buf.Write(s.raw[cursor:])
	if buf.Len() > shareTimelineMax {
		return empty, errors.New("轨迹过长")
	}
	tl := defaultSceneTimeline(0)
	if err := tl.readXML(ctx, buf.Bytes(), sceneTimelineClues{}); err != nil {
		return empty, err
	}
	if tl.Keyframes != count || tl.Tracks != len(s.tracks) {
		return empty, errors.New("连续草稿复读失败")
	}
	if err := s.current(); err != nil {
		return empty, err
	}
	draft.xml = buf.Bytes()
	draft.Output = kkHash(draft.xml)
	return draft, nil
}

func sameMotionCurve(a, b []map[string]string) bool {
	return slices.EqualFunc(a, b, sameSingles)
}
