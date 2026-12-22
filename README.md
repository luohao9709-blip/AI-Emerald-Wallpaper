# AI · EMERALD

一张以祖母绿为主调的极简未来感「AI」桌面壁纸。

定制的宽体几何字母 **A** 与斜切倒角的 **I** 构成主视觉：薄荷绿高光过渡到深祖母绿玻璃质感，右上与左下各有一道细轨道光环，周围点缀少量失焦微尘。

![AI · EMERALD 壁纸预览](AI-Emerald-1080p.png)

## 仓库地址

GitHub：[luohao9709-blip/AI-Emerald-Wallpaper](https://github.com/luohao9709-blip/AI-Emerald-Wallpaper)

## 成品

| 文件 | 尺寸 | 用途 |
| --- | --- | --- |
| `AI-Emerald-4K.png` | 3840 × 2160 | 4K / 2K 屏幕母版 |
| `AI-Emerald-1080p.png` | 1920 × 1080 | 1080p 屏幕 |

## 生成

整张图由几何与光效程序化绘制，无外部图片素材，使用 Python + Pillow + NumPy。

```powershell
pip install pillow numpy
python render_wallpaper.py --width 3840 --height 2160 --out AI-Emerald-4K.png
python render_wallpaper.py --width 1920 --height 1080 --out AI-Emerald-1080p.png
```

脚本使用 Windows 自带的 Bahnschrift 字体（`C:\Windows\Fonts\bahnschrift.ttf`），生成时需有该字体文件。

可在 `render_wallpaper.py` 顶部的 `TITLE_STOPS` 调整字母渐变配色，或修改 `TITLE_STOPS` 下方的版式参数重新生成。
