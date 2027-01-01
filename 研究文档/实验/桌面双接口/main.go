// Copyright (c) 2026 hazyshore. LicenseRef-MITNC-1.1. See ../notices/OnionProtocol.txt.
// Research overlay for OnionProtocol, preserving the original desktop entry.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"onionprotocol-desktop/internal/desktop"
	"os"
	"os/signal"
	"strconv"
)

// Wails v2 loads icon 3 for the window and IDI_APPLICATION (32512) for its class.
//go:generate go-winres make --in winres.json --arch amd64 --out appicon

func main() {
	if len(os.Args) > 1 && os.Args[1] == "--kkai-http" {
		var port uint64
		var err error
		if len(os.Args) == 4 {
			port, err = strconv.ParseUint(os.Args[3], 10, 16)
		}
		if err != nil || len(os.Args) < 3 || len(os.Args) > 4 {
			fmt.Fprintln(os.Stderr, "--kkai-http <scene.png> [port]")
			os.Exit(2)
		}
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
		defer stop()
		if err := desktop.RunKKAIHTTP(ctx, os.Args[2], uint16(port)); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) == 3 && os.Args[1] == "--kkai-ask" {
		app := &desktop.App{}
		view, err := app.SceneAnalyze(os.Args[2])
		var prompt string
		if err == nil {
			err = json.NewDecoder(os.Stdin).Decode(&prompt)
		}
		if err == nil {
			var reply desktop.KKAIReply
			reply, err = app.KKAIAsk(view.ID, prompt)
			if err == nil {
				err = json.NewEncoder(os.Stdout).Encode(reply)
			}
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) > 1 && os.Args[1] == "--kkai-mcp" {
		if len(os.Args) != 3 {
			fmt.Fprintln(os.Stderr, "--kkai-mcp <scene.png>")
			os.Exit(2)
		}
		if err := desktop.RunKKAIMCP(context.Background(), os.Args[2]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	desktop.Run()
}
