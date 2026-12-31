// Copyright (c) 2026 hazyshore. LicenseRef-MITNC-1.1. See ../notices/OnionProtocol.txt.
// Research overlay for OnionProtocol, preserving the original desktop entry.
package main

import (
	"context"
	"fmt"
	"onionprotocol-desktop/internal/desktop"
	"os"
)

func main() {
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
