#!/bin/sh
ADDON_NAME=relikd-laser-box-tools

cd "$(dirname "$0")" || exit 1

DONT_ASK=false
ICON_SIZE=0
while [ $# -gt 0 ]; do
	case $1 in
		-f|-y|-q|-u) DONT_ASK=true;;
		-i) shift; ICON_SIZE=$1;;
		*);;
	esac
	shift
done

##############################################
# detect inkscape user paths & helper methods
##############################################

OS=$(uname -s)

detect_inkscape_binary() {
	if [ "$OS" = Darwin ]; then
		bundle=$(mdfind "kMDItemCFBundleIdentifier == 'org.inkscape.Inkscape'" | head -n 1)
		INKSCAPE_BINARY="$bundle/Contents/MacOS/inkscape"
	elif [ "$OS" = Linux ]; then
		INKSCAPE_BINARY=$(command -v inkscape 2>/dev/null || true)
	else
		echo 'Unsupported operating system. Follow manual installation steps.' >&2
		exit 1
	fi
	[ -x "$INKSCAPE_BINARY" ]
}

detect_user_data_dir() {
	USER_DATA=$("$INKSCAPE_BINARY" --user-data-directory 2>/dev/null | tail -n 1)

	if [ "$OS" = Linux ] && [ ! -d "$USER_DATA" ]; then
		if [ -d "$HOME/.config/inkscape" ]; then
			USER_DATA="$HOME/.config/inkscape"
		elif [ -d "$HOME/.inkscape" ]; then
			USER_DATA="$HOME/.inkscape"
		fi
	fi
	[ -d "$USER_DATA" ]
}

detect_system_data_dir() {
	SYSTEM_DATA=$("$INKSCAPE_BINARY" --system-data-directory 2>/dev/null | tail -n 1)

	if [ "$OS" = Linux ] && [ ! -d "$SYSTEM_DATA" ]; then
		if [ -d /usr/share/inkscape ]; then
			SYSTEM_DATA=/usr/share/inkscape
		elif [ -d /usr/local/share/inkscape ]; then
			SYSTEM_DATA=/usr/local/share/inkscape
		fi
	fi
	[ -d "$SYSTEM_DATA" ]
}

ask_overwrite() {
	if $DONT_ASK; then
		return
	fi
	printf 'Addon already exists. Overwrite? [Y/n] '
	read -r ans
	case "$ans" in
		[nN]*) echo 'Abort'; exit 0;;
		*) ;;
	esac
}

ask_install_method() {
	if [ -L "$USER_DATA/extensions/$ADDON_NAME" ]; then
		fallback=symlink
	else
		fallback=copy
	fi
	if $DONT_ASK; then
		METHOD=$fallback
		return
	fi
	echo 'How do you want to install this addon?'
	echo ' [c]opy:    Assets are copied (standalone install).'
	echo '            (this install dir can be deleted afterwards)'
	echo ' [s]ymlink: Assets are linked and automatically updated.'
	echo '            Usually "git pull" is enough to update the addon.'
	echo '            (this install dir must stay at exactly this place)'
	echo
	echo 'In either case, you can re-run this install script to change it later on.'
	printf "(default: %s): " $fallback
	read -r ans
	case "${ans:-$fallback}" in
	  [sS]*) METHOD='symlink';;
	  *) METHOD='copy';;
	esac
}

install_extension() {
	mkdir -p "$USER_DATA/extensions"
	rm -rf "$USER_DATA/extensions/$ADDON_NAME"
	if [ $METHOD = 'symlink' ]; then
		ln -s "$PWD/extension" "$USER_DATA/extensions/$ADDON_NAME"
	else
		cp -R extension "$USER_DATA/extensions/$ADDON_NAME"
	fi
}

install_icons() {
	mkdir -p "$USER_DATA/icons"
	for x in icons/*.svg; do
		rm -rf "${USER_DATA:-}/$x"
		if [ $METHOD = 'symlink' ]; then
			ln -s "$PWD/$x" "$USER_DATA/$x"
		else
			cp "$x" "$USER_DATA/$x"
		fi
	done
}


###################
# main entry point
###################

if ! detect_inkscape_binary; then
	echo 'Inkscape binary not found. Follow manual installation steps.' >&2
	exit 1
elif ! detect_user_data_dir; then
	echo "Inkscape user-data directory not found. Follow manual installation steps." >&2
	exit 1
fi

echo "Installing '$ADDON_NAME' ..."

if [ -e "$USER_DATA/extensions/$ADDON_NAME" ]; then
	ask_overwrite
fi

ask_install_method
echo "Install method: $METHOD"

install_extension

if [ -d icons ]; then
	install_icons
fi

if detect_system_data_dir; then
	python3 install_toolbars.py "$USER_DATA" "$SYSTEM_DATA" --i "$ICON_SIZE"
else
	echo "ERROR: Could not install ui toolbars." >&2
	exit 1
fi
