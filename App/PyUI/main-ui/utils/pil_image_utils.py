
import os

from PIL import Image

from utils.image_utils import ImageUtils
from utils.logger import PyUiLogger


class PilImageUtils(ImageUtils):
    def convert_from_jpg_to_qoi(self, jpg_path: str, qoi_path: str) -> None:
        with Image.open(jpg_path) as img:
            img.save(qoi_path, "QOI")

    def convert_from_jpg_to_png(self, jpg_path: str, png_path: str) -> None:
        with Image.open(jpg_path) as img:
            img.save(png_path, "PNG")

    def shrink_image_if_needed(self, input_path: str, output_path: str, max_width: int, max_height: int) -> bool:
        img = Image.open(input_path)
        actual_width, actual_height = img.size

        # Only shrink if necessary
        if actual_width > max_width or actual_height > max_height:
            aspect_ratio = actual_width / actual_height
            if actual_width / max_width > actual_height / max_height:
                new_width = max_width
                new_height = int(max_width / aspect_ratio)
            else:
                new_height = max_height
                new_width = int(max_height * aspect_ratio)

            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            img.save(output_path)
            PyUiLogger().get_logger().info(f"Scaled: {input_path} to {output_path} ({actual_width}x{actual_height}) -> {new_width}x{new_height}")
            return True
        else:
            # Image is already small enough; just copy
            # shutil.copyfile(input_path, output_path)
            PyUiLogger().get_logger().info(
                f"Skipping as already small enough: {input_path} → {output_path} ({actual_width}x{actual_height})"
            )
            return False
            
    def resize_image(self, input_path: str, output_path: str, max_width: int, max_height: int, preserve_aspect_ratio: bool = True, target_alpha_channel: float | None = None) -> None:
        img = Image.open(input_path)
        actual_width, actual_height = img.size

        if preserve_aspect_ratio:
            aspect_ratio = actual_width / actual_height
            if actual_width / max_width > actual_height / max_height:
                new_width = max_width
                new_height = int(max_width / aspect_ratio)
            else:
                new_height = max_height
                new_width = int(max_height * aspect_ratio)
        else:
            new_width = max_width
            new_height = max_height

        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        img.save(output_path)
        PyUiLogger().get_logger().info(f"Scaled: {input_path} to {output_path} -> {new_width}x{new_height}")

    def get_image_dimensions(self, path: str) -> tuple[int, int]:
        try:
            with Image.open(path) as img:
                return img.width, img.height
        except (OSError, ValueError):
            PyUiLogger().get_logger().warning(f"Unable to get image dimensions for {path}")
            return 0,0
        
        
    def convert_from_png_to_qoi(self, png_path: str, qoi_path: str | None = None) -> str | None:
        """
        Converts a PNG file to a 32-bit RGBA QOI using ffmpeg.
        The QOI will be in the same directory with the same basename.
        """
        if png_path.lower().endswith(".qoi"):
            PyUiLogger().get_logger().info(f"{png_path} is already a qoi")
            return
        if not png_path.lower().endswith(".png"):
            PyUiLogger().get_logger().warning(f"{png_path} is not a png")

        if(qoi_path is None):
            qoi_path = os.path.splitext(png_path)[0] + ".qoi"

        # Open PNG
        with Image.open(png_path) as img:
            # Ensure 32-bit RGBA
            img = img.convert("RGBA")
            # Save as QOI
            img.save(qoi_path, format="QOI")

        PyUiLogger().get_logger().info(f"Converted {png_path} ==> {qoi_path}")

        return qoi_path