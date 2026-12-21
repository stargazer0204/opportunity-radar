// Opportunity Radar launcher: execute only the adjacent, bundled app and runtime.
// Build: GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -H=windowsgui" main_windows.go
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

func alert(s string) {
	title, _ := syscall.UTF16PtrFromString("Opportunity Radar")
	message, _ := syscall.UTF16PtrFromString(s)
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(
		0, uintptr(unsafe.Pointer(message)), uintptr(unsafe.Pointer(title)), 0x10,
	)
}

func main() {
	exe, err := os.Executable()
	if err != nil {
		alert("Could not locate the app. Extract the full downloaded ZIP and try again.")
		return
	}
	base := filepath.Dir(exe)
	runner := filepath.Join(base, "runtime", "pythonw.exe")
	app := filepath.Join(base, "v3app.py")
	for _, path := range []string{runner, app} {
		info, err := os.Stat(path)
		if err != nil || !info.Mode().IsRegular() {
			alert("An app file is missing. In Windows Explorer, select Extract All on the ZIP, then open Opportunity Radar.exe from the extracted folder.")
			return
		}
	}
	cmd := exec.Command(runner, app)
	cmd.Dir = base
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	if err := cmd.Run(); err != nil {
		alert(fmt.Sprintf("The app could not start or exited unexpectedly (%v). Keep all extracted files together. To diagnose, use the console launcher provided in the folder.", err))
	}
}
