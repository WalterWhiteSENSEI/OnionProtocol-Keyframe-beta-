// Isolated Go -> C++ experiment. One rig, a rejected batch, then a complete arm trajectory.
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"os/exec"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

type request struct {
	Session                string
	Actor, Shoulder, Elbow int
	Upper, Lower           []float64
	Delta, Pole            []float64
	Segments               int
}

// A single batch can fall below the resolution of this Go runtime's wall clock.
var kernel = syscall.NewLazyDLL("kernel32.dll")
var frequency = kernel.NewProc("QueryPerformanceFrequency")
var counter = kernel.NewProc("QueryPerformanceCounter")

func ticks(proc *syscall.LazyProc) (int64, error) {
	var value int64
	ok, _, err := proc.Call(uintptr(unsafe.Pointer(&value)))
	if ok == 0 {
		return 0, err
	}
	return value, nil
}

func validRotation(values []float64) bool {
	if len(values) == 1 {
		return math.Abs(values[0]) <= 30
	}
	norm := 0.0
	for _, v := range values {
		norm += v * v
	}
	return math.Abs(norm-1) < 1e-9 && values[3] >= math.Cos(math.Pi/12)-1e-12
}

func solve(ctx context.Context, r request) error {
	if len(r.Session) != 32 || r.Shoulder == r.Elbow || r.Segments < 2 || r.Segments > 100 ||
		len(r.Upper) != 3 || len(r.Lower) != 3 {
		return errors.New("invalid binding or key count")
	}
	var args []string
	format, width, invalid := "ARM1", 1, "1000 0"
	if len(r.Delta) == 3 && len(r.Pole) == 3 {
		args = append(args, "--spatial")
		format, width, invalid = "ARM3", 4, "1000 0 0"
	} else if len(r.Delta) != 2 || len(r.Pole) != 0 {
		return errors.New("invalid target or pole dimensions")
	}
	cmd := exec.CommandContext(ctx, "./arm.exe", args...)
	input, err := cmd.StdinPipe()
	if err != nil {
		return err
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		return err
	}
	if err = cmd.Start(); err != nil {
		return err
	}
	defer func() {
		if cmd.ProcessState == nil {
			input.Close()
			cmd.Wait()
		}
	}()
	reader := bufio.NewReader(output)
	exchange := func(request string) (string, error) {
		if _, err := fmt.Fprintln(input, request); err != nil {
			return "", err
		}
		reply, err := reader.ReadString('\n')
		return strings.TrimSpace(reply), err
	}
	var rig strings.Builder
	for _, vector := range [][]float64{r.Upper[:len(r.Delta)], r.Lower[:len(r.Delta)], r.Pole} {
		for _, component := range vector {
			fmt.Fprintf(&rig, " %.17g", component)
		}
	}
	ready, err := exchange(rig.String())
	if err != nil || ready != "READY" {
		return fmt.Errorf("rig failed: %q %v", ready, err)
	}

	count := r.Segments + 1
	var targets strings.Builder
	fmt.Fprint(&targets, count)
	for k := 0; k < count; k++ {
		t := float64(k) / float64(r.Segments)
		weight := (1 - math.Cos(2*math.Pi*t)) * 0.5
		for j, delta := range r.Delta {
			fmt.Fprintf(&targets, " %.17g", r.Upper[j]+r.Lower[j]+weight*delta)
		}
	}
	// Verify rejection is atomic and a subsequent request still works.
	_, validTargets, _ := strings.Cut(targets.String(), " ")
	reject, err := exchange(fmt.Sprintf("%d %s %s", count+1, validTargets, invalid))
	if err != nil || reject != "UNREACHABLE_OR_OUT_OF_RANGE" {
		return fmt.Errorf("unexpected rejection response: %q %v", reject, err)
	}
	hz, err := ticks(frequency)
	if err != nil || hz <= 0 {
		return fmt.Errorf("invalid timer frequency: %v", err)
	}
	start, err := ticks(counter)
	if err != nil {
		return err
	}
	batch, err := exchange(targets.String())
	if err != nil {
		return err
	}
	end, err := ticks(counter)
	elapsed := (end - start) * 1000000 / hz
	if err != nil {
		return err
	}
	input.Close()
	if err = cmd.Wait(); err != nil {
		return err
	}

	fields := strings.NewReader(batch)
	var n int
	if _, err := fmt.Fscan(fields, &n); err != nil || n != count {
		return fmt.Errorf("invalid batch: %q", batch)
	}
	var result bytes.Buffer
	fmt.Fprintf(&result, "%s\t%s\t%d\t%d\t%d\t%d\t%d\t%s\n",
		format, r.Session, r.Actor, r.Shoulder, r.Elbow, n, elapsed, reject)
	for i := 0; i < n; i++ {
		fmt.Fprintf(&result, "%.9g", float64(i)/float64(n-1))
		for joint := 0; joint < 2; joint++ {
			rotation := make([]float64, width)
			for j := range rotation {
				if _, err := fmt.Fscan(fields, &rotation[j]); err != nil {
					return err
				}
			}
			if !validRotation(rotation) {
				return errors.New("invalid rotation or outside experiment range")
			}
			for _, value := range rotation {
				fmt.Fprintf(&result, "\t%.12g", value)
			}
		}
		result.WriteByte('\n')
	}
	if fields.Len() != 0 {
		return errors.New("unexpected trailing fields")
	}
	if err := os.WriteFile("arm.tmp", result.Bytes(), 0600); err != nil {
		return err
	}
	return os.Rename("arm.tmp", "arm.tsv")
}

func run() error {
	ctx, cancel := context.WithTimeout(context.Background(), 95*time.Second)
	defer cancel()
	for {
		data, err := os.ReadFile("arm.json")
		if err == nil {
			var r request
			if err := json.Unmarshal(data, &r); err != nil {
				return err
			}
			return solve(ctx, r)
		}
		if !os.IsNotExist(err) {
			return err
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(20 * time.Millisecond):
		}
	}
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
