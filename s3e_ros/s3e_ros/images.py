"""Reading ``sensor_msgs/Image`` messages without cv_bridge."""

import numpy as np
from PIL import Image


def image_message_to_pil(message) -> Image.Image:
    """A colour ``sensor_msgs/Image`` (rgb8 or bgr8) as an RGB PIL image."""
    if message.encoding not in ("rgb8", "bgr8"):
        raise ValueError(
            f"Unsupported image encoding {message.encoding!r}; expected rgb8 or bgr8")
    # A row is `step` bytes long, which may include padding after the pixels.
    rows = np.frombuffer(message.data, dtype=np.uint8).reshape(message.height, message.step)
    pixels = rows[:, :message.width * 3].reshape(message.height, message.width, 3)
    if message.encoding == "bgr8":
        pixels = pixels[:, :, ::-1]
    return Image.fromarray(np.ascontiguousarray(pixels))
