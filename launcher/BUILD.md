# Windows launcher source

From this folder, optionally generate the icon with a Python interpreter that has Pillow installed, then use MinGW windres to compile radar.rc into radar_amd64.syso. The icon is optional; you can also build the Go launcher without the resource object.

Use an official Go toolchain with GO111MODULE=off, GOOS=windows, GOARCH=amd64 and CGO_ENABLED=0, and build with go build -trimpath -ldflags "-H=windowsgui" -o "../Opportunity Radar.exe" .

For portable distribution, obtain the official CPython Windows x64 embeddable runtime from python.org. Keep its original license in runtime/, and add a line containing .. to its ._pth file so it can import the adjacent application modules. Include the Python source, ui/, and listings.json adjacent to the EXE and runtime/. For personal testing there is no need to build any binary: run from source as shown in the main README.

Verify the build on Windows before distributing it. The launcher is not signed.
