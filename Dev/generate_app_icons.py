from PIL import Image, ImageOps
from pathlib import Path

def create_square_icon(src_path: Path, output_path: Path, size: int, padding_pct: float = 0.15, bg_color=(255, 255, 255, 255)):
    src = Image.open(src_path).convert("RGBA")
    
    # Target square size
    canvas = Image.new("RGBA", (size, size), bg_color)
    
    # Calculate available inner dimension with padding
    inner_w = int(size * (1 - 2 * padding_pct))
    inner_h = int(size * (1 - 2 * padding_pct))
    
    # Maintain aspect ratio
    src_ratio = src.width / src.height
    inner_ratio = inner_w / inner_h
    
    if src_ratio > inner_ratio:
        new_w = inner_w
        new_h = int(inner_w / src_ratio)
    else:
        new_h = inner_h
        new_w = int(inner_h * src_ratio)
        
    resized_src = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
    
    # Paste centered
    offset_x = (size - new_w) // 2
    offset_y = (size - new_h) // 2
    canvas.paste(resized_src, (offset_x, offset_y), resized_src)
    
    # Convert to RGB if saving as ICO or if no transparency needed for solid icon
    rgb_canvas = canvas.convert("RGB")
    
    if output_path.suffix.lower() == ".ico":
        canvas.save(output_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    else:
        canvas.save(output_path, format="PNG")
    print(f"Generated: {output_path} ({size}x{size})")

def main():
    root = Path(r"C:\Apps\CEFA")
    src_icon = root / "CEFAAppIcon.jpg"
    if not src_icon.exists():
        src_icon = root / "CEFA Logo.jpg"
        
    static_dirs = [
        root / "Dev" / "static",
        root / "Live" / "static",
        root / "Dev" / "Mobile" / "static",
        root / "Live" / "Mobile" / "static"
    ]
    
    for s_dir in static_dirs:
        s_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Favicon PNG & ICO
        create_square_icon(src_icon, s_dir / "favicon.png", 32, padding_pct=0.08)
        create_square_icon(src_icon, s_dir / "favicon.ico", 256, padding_pct=0.08)
        
        # 2. Apple Touch Icon (180x180)
        create_square_icon(src_icon, s_dir / "apple-touch-icon.png", 180, padding_pct=0.10)
        create_square_icon(src_icon, s_dir / "apple-touch-icon-180x180.png", 180, padding_pct=0.10)
        
        # 3. Standard PWA Icons (192 & 512)
        create_square_icon(src_icon, s_dir / "icon-192.png", 192, padding_pct=0.10)
        create_square_icon(src_icon, s_dir / "icon-512.png", 512, padding_pct=0.10)
        
        # 4. Maskable PWA Icons (Safe zone padding 20%)
        create_square_icon(src_icon, s_dir / "icon-maskable-192.png", 192, padding_pct=0.20)
        create_square_icon(src_icon, s_dir / "icon-maskable-512.png", 512, padding_pct=0.20)

if __name__ == "__main__":
    main()
