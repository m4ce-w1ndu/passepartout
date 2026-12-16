# Passepartout

A quiet dark theme for [Ventoy](https://www.ventoy.net), with a small set of rescue tools to go with it.
Named after the master key that opens every door.

![Passepartout main menu](docs/screenshot.png)

- Opens in folder view, with readable names, an icon for each folder and a short tip for each tool
- Sorts operating systems into their own submenu: Windows, Linux, BSD, Android and virtualization hosts
- Any ISO you add shows up by itself and gets an icon from its folder or file name
- Keeps the settings you already have in `ventoy.json`

## Install

Plug in your Ventoy stick, open it in your file manager so it is mounted, then:

```sh
./install.sh theme     # the look, menu names and folders
./install.sh tools     # optional: download the rescue tools, about 3.1 GB
```

The stick is found automatically. If you have several, pass the mount point: `./install.sh theme /path/to/stick`.

To start from a blank USB disk, install Ventoy first. **This erases the disk**:

```sh
./install.sh new /dev/sdX
```

It only accepts USB disks that are not mounted, and asks you to type the device name before doing anything.

To go back to how the stick was: `./install.sh uninstall`. Your ISOs and folders stay.

Needs Linux with `bash`, `python3`, `curl` and `unzip`.

## Tools

| Folder | Tool | Use |
|---|---|---|
| Diagnostics | Memtest86+ (64-bit and 32-bit) | RAM test |
| Diagnostics | HDAT2 Lite | Disk test and bad sectors, legacy BIOS only. Type `HDAT2` at the prompt |
| Disk | GParted Live | Partition editor |
| Disk | Clonezilla Live | Disk imaging and cloning |
| Disk-Wipe | ShredOS | Secure erase. **Destroys data** |
| Network | netboot.xyz | Start OS installers over the internet |
| Rescue | SystemRescue | Data recovery and repair |
| Rescue | Super GRUB2 Disk | Start systems with a broken bootloader |
| Rescue | Alpine Linux | Small live shell |

Each download comes from the project's own site or release page and is checked against the SHA-256 in
[`config/tools.json`](config/tools.json). To update a tool, change its `path`, `url` and `sha256` there.

## Adding your own ISOs

Copy them into any folder, for example `OS/Linux`. Nothing else is needed.

To give one a nicer name, add it to `menu_alias` in `ventoy/ventoy.json` on the stick:

```json
{ "image": "/OS/Windows/Win11_****_Italian_x64_v2.iso", "alias": "Windows 11" }
```

Each `*` stands for exactly one character, so this matches `25H2` as well as `26H2`.
Use `"dir"` instead of `"image"` to rename a folder in the menu.

## Changing the look

```sh
tools/build_theme.py --title "My Toolkit" --accent 7fb2a6   # needs Pillow and rsvg-convert
tools/preview.sh                                            # needs QEMU and edk2-ovmf
```

`preview.sh` boots the real Ventoy menu in a window, without a USB stick or root. Its ISOs are empty
placeholders, so they do not start.

## License

Scripts, configuration and artwork: [MIT](LICENSE). The bitmap fonts in `theme/fonts` and the title image are
made from Adwaita Sans, which is based on Inter, under the [SIL Open Font License](theme/fonts/OFL.txt).
Ventoy and the downloaded tools have their own licenses and are not included here.
