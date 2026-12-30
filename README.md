# Font Generator Scripts for [Hypixel SkyBlock Wiki](https://hypixelskyblock.minecraft.wiki/)

## Installation

The scripts can be saved whereever, additionally the following Python libraries need to be installed:

```
pip install fonttools pillow (brotli)
```
- `fonttools` for generating the TTF font files
- `pillow` for reading the original font textures
- `brotli` *(optional)* for additionally generating the WOFF2 font files

## Usage

For both scripts the font metadata is defined in the scripts themselves and can be edited there (make sure to bump the font versions when new ones are generated).

### SkyBlock icons font
```
python pack2ttf.py <path to pack>.zip -o <destination path.ttf> (--woff2)
```
Example: `python pack2ttf.py 104.zip -o Hypixel-SkyBlock.ttf --woff2`  
-> reads all font glyphs from "104.zip" in the same directory and generates "Hypixel-SkyBlock.ttf" & "Hypixel-SkyBlock.woff2" from them

(Expects a `LICENSE-SKYBLOCK` file in the same directory as the script to read the font license text from, which is included in this repo)

### Minecraft default font
```
python mcfont2ttf.py <path to Minecraft version>.jar -o <destination path.ttf> (--woff2)
```
Minecraft version jar files can be found in `.minecraft/versions/<version>/`. Requires 1.13 or later (due to the font JSON file format).

Example: `python mcfont2ttf.py 26.4.1.jar -o Minecraft.ttf --woff2`  
-> reads all font glyphs under the namespace "minecraft:default" from "26.4.1.jar" in the same directory and generates "Minecraft.ttf" & "Minecraft.woff2" from them

(Expects a `LICENSE-MINECRAFT` file in the same directory as the script to read the font license text from, which is included in this repo)

This script additionally prints out the unicode ranges used in the generated font to be used in CSS font-family declarations.

The Wiki uses a .woff file in combination with the .woff2 for this font, which this script doesn't generate. It can be created from the .ttf file using [FontForge](https://fontforge.org/en-US/) (FOSS).

## Disclaimer

These scripts have been created with the help of AI, so I don't have to spend ages getting back into Python (which I only rarely use) and learning about font & image file libraries, however I have reviewed and tweaked the resulting code and made sure it works as intended!

## License

These scripts are available under the [MIT license](LICENSE)!