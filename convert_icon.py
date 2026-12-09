from PIL import Image
import os

png_path = r'C:\Users\Administrator\Desktop\moviesseries library\Cinematic Reel of Shadows and Dreams.png'
ico_path = r'C:\Users\Administrator\Desktop\moviesseries library\src\assets\movie.ico'

# Open the PNG image
img = Image.open(png_path)
print(f"Original image: {img.size}, {img.format}, {img.mode}")

# Convert to RGBA if not already
if img.mode != 'RGBA':
    img = img.convert('RGBA')

# Create ICO file - 256x256 is good for application icons
# ICO can contain multiple sizes, let's create a good icon with multiple sizes
sizes = [(64, 64), (128, 128), (256, 256)]

# Resize and save as ICO - start with 256x256
ico_img = img.resize((256, 256), Image.LANCZOS)

# Save the ICO file with multiple sizes
ico_img.save(ico_path, format='ICO', sizes=sizes)
print(f"ICO file saved to: {ico_path}")

# Also copy/replace the movie.ico in movie_library/assets
movie_library_ico = r'C:\Users\Administrator\Desktop\moviesseries library\movie_library\assets\movie.ico'
import shutil
shutil.copy2(ico_path, movie_library_ico)
print(f"Copied to: {movie_library_ico}")

# Verify
img2 = Image.open(ico_path)
print(f"ICO verified: {img2.size}, {img2.format}")