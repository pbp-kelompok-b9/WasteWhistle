import base64
import binascii
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers


class EvidenceField(serializers.Field):
    """Validate before allocating a full raster; store only a normalized JPEG."""
    max_bytes = 1536 * 1024

    def to_internal_value(self, data):
        if not isinstance(data, str) or len(data) > 4 * self.max_bytes // 3:
            raise serializers.ValidationError("Ukuran foto maksimal 1,5 MiB.")
        try:
            raw = base64.b64decode(data, validate=True)
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG")) as source:
                if source.width * source.height > 12_000_000:
                    raise serializers.ValidationError("Resolusi foto terlalu besar.")
                source.load()
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((1280, 1280))
                output = BytesIO()
                image.save(output, format="JPEG", quality=85)
                return output.getvalue()
        except (binascii.Error, ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise serializers.ValidationError("Pilih berkas foto JPEG atau PNG yang valid.") from exc
