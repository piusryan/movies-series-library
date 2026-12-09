from PIL import Image
import struct
import os

png_path = r'C:\Users\Administrator\Desktop\moviesseries library\Cinematic Reel of Shadows and Dreams.png'
ico_path = r'C:\Users\Administrator\Desktop\moviesseries library\src\assets\movie.ico'

# Open the PNG image and create multiple sizes
img = Image.open(png_path)
print(f"Original image: {img.size}, {img.format}, {img.mode}")

# Convert to RGBA if not already
if img.mode != 'RGBA':
    img = img.convert('RGBA')

# Define Windows icon sizes
sizes = [(16, 16), (32, 32), (48, 48), (256, 256)]

# Resize all images
resized_images = []
for size in sizes:
    resized = img.resize(size, Image.LANCZOS)
    resized_images.append(resized)
    print(f"  Resized to {size}: {resized.size}")

# Create ICO file manually using PIL's save for each frame
# Actually, let's use PIL's save with format='ICO' but manually

# Try using PIL's ICO saving - save first frame, then we'll add others
# The trick is to use the 'sizes' parameter correctly

# Save the first frame
first_img = resized_images[0]
first_img.save(ico_path, format='ICO', sizes=[f.size for f in resized_images])

# Now verify
img_ico = Image.open(ico_path)
print(f"\nICO file info after save:")
print(f"  Size: {img_ico.size}, Format: {img_ico.format}, Mode: {img_ico.mode}")

if hasattr(img_ico, 'n_frames'):
    print(f"  Number of frames: {img_ico.n_frames}")
    for i in range(img_ico.n_frames):
        img_ico.seek(i)
        print(f"  Frame {i}: size={img_ico.size}, mode={img_ico.mode}")
else:
    print("  (single-frame ICO)")

# Also update the movie_library/assets copy
movie_library_ico = r'C:\Users\Administrator\Desktop\moviesseries library\movie_library\assets\movie.ico'
import shutil
shutil.copy2(ico_path, movie_library_ico)
print(f"\nCopied to: {movie_library_ico}")