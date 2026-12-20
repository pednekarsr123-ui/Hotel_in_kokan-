
import warnings

import cloudinary
import cloudinary.uploader

from decouple import config
from PIL import Image, UnidentifiedImageError


WATERPARK_CLOUDINARY_FOLDER = "hotelinkonkan/waterpark"

MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_PIXELS = 40_000_000

ALLOWED_IMAGE_FORMATS = {
    "JPEG",
    "PNG",
    "WEBP",
}


class WaterparkImageError(Exception):
    """Raised when a waterpark image cannot be safely processed."""


def configure_cloudinary():
    """
    Configure Cloudinary using credentials from backend/.env.
    """

    cloud_name = config("CLOUDINARY_CLOUD_NAME", default="")
    api_key = config("CLOUDINARY_API_KEY", default="")
    api_secret = config("CLOUDINARY_API_SECRET", default="")

    if not cloud_name or not api_key or not api_secret:
        raise WaterparkImageError(
            "Cloudinary configuration is incomplete. "
            "Check the backend environment configuration."
        )

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def validate_waterpark_image(uploaded_file):
    """
    Validate uploaded image size, format and dimensions.
    """

    if not uploaded_file:
        raise WaterparkImageError("Please select an image.")

    if uploaded_file.size > MAX_IMAGE_SIZE:
        raise WaterparkImageError(
            "Image size must not exceed 10 MB."
        )

    if uploaded_file.size <= 0:
        raise WaterparkImageError("The uploaded image is empty.")

    try:
        uploaded_file.seek(0)

        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            with Image.open(uploaded_file) as image:
                image_format = image.format
                width, height = image.size

                if image_format not in ALLOWED_IMAGE_FORMATS:
                    raise WaterparkImageError(
                        "Only JPEG, PNG and WebP images are allowed."
                    )

                if width <= 0 or height <= 0:
                    raise WaterparkImageError(
                        "The uploaded image has invalid dimensions."
                    )

                if width * height > MAX_IMAGE_PIXELS:
                    raise WaterparkImageError(
                        "The image dimensions are too large."
                    )

                image.verify()

    except WaterparkImageError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise WaterparkImageError(
            "The uploaded file is not a valid supported image."
        ) from exc

    finally:
        uploaded_file.seek(0)

    return {
        "format": image_format,
        "width": width,
        "height": height,
    }


def upload_waterpark_image(uploaded_file):
    """
    Validate and upload an image to the Waterpark Cloudinary folder.

    Returns Cloudinary metadata needed by WaterparkImage.
    """

    image_info = validate_waterpark_image(uploaded_file)

    configure_cloudinary()

    try:
        uploaded_file.seek(0)

        result = cloudinary.uploader.upload(
            uploaded_file,
            folder=WATERPARK_CLOUDINARY_FOLDER,
            resource_type="image",
            unique_filename=True,
            overwrite=False,
            use_filename=False,
            allowed_formats=["jpg", "jpeg", "png", "webp"],
        )

    except Exception as exc:
        raise WaterparkImageError(
            "The image could not be uploaded to Cloudinary. "
            "Please try again."
        ) from exc

    secure_url = result.get("secure_url")
    public_id = result.get("public_id")

    if not secure_url or not public_id:
        raise WaterparkImageError(
            "Cloudinary did not return the required image details."
        )

    return {
        "image_url": secure_url,
        "cloudinary_public_id": public_id,
        "format": result.get("format", image_info["format"]),
        "width": result.get("width", image_info["width"]),
        "height": result.get("height", image_info["height"]),
        "bytes": result.get("bytes", uploaded_file.size),
    }


def delete_waterpark_image(cloudinary_public_id):
    """
    Delete only images belonging to the Waterpark folder.
    """

    if (
        not cloudinary_public_id
        or not cloudinary_public_id.startswith(
            WATERPARK_CLOUDINARY_FOLDER + "/"
        )
    ):
        raise WaterparkImageError(
            "This image does not belong to the Waterpark folder."
        )

    configure_cloudinary()

    try:
        result = cloudinary.uploader.destroy(
            cloudinary_public_id,
            resource_type="image",
            invalidate=True,
        )

    except Exception as exc:
        raise WaterparkImageError(
            "The image could not be deleted from Cloudinary."
        ) from exc

    if result.get("result") not in {"ok", "not found"}:
        raise WaterparkImageError(
            "Cloudinary could not confirm image deletion."
        )

    return result
