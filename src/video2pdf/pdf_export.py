from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image


def create_pdf(image_paths: list[Path], output_path: Path) -> Path:
    if not image_paths:
        raise ValueError("Cannot create PDF without images")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    objects: list[bytes] = []
    page_object_ids: list[int] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"")

    for image_path in image_paths:
        width, height, jpeg_bytes = _jpeg_payload(image_path)
        image_id = len(objects) + 1
        objects.append(
            b"<< /Type /XObject /Subtype /Image "
            + f"/Width {width} /Height {height} ".encode("ascii")
            + b"/ColorSpace /DeviceRGB /BitsPerComponent 8 "
            + b"/Filter /DCTDecode "
            + f"/Length {len(jpeg_bytes)} >>\nstream\n".encode("ascii")
            + jpeg_bytes
            + b"\nendstream"
        )
        content = f"q {width} 0 0 {height} 0 0 cm /Im0 Do Q".encode("ascii")
        content_id = len(objects) + 1
        objects.append(
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content
            + b"\nendstream"
        )
        page_id = len(objects) + 1
        page_object_ids.append(page_id)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R "
            + f"/MediaBox [0 0 {width} {height}] ".encode("ascii")
            + b"/Resources << /XObject << /Im0 "
            + f"{image_id} 0 R".encode("ascii")
            + b" >> >> /Contents "
            + f"{content_id} 0 R".encode("ascii")
            + b" >>"
        )

    kids = " ".join(f"{page_id} 0 R" for page_id in page_object_ids).encode("ascii")
    objects[1] = (
        b"<< /Type /Pages /Kids ["
        + kids
        + f"] /Count {len(page_object_ids)} >>".encode("ascii")
    )

    _write_pdf(output_path, objects)
    return output_path


def _jpeg_payload(path: Path) -> tuple[int, int, bytes]:
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        buffer = BytesIO()
        rgb.save(buffer, format="JPEG", quality=88, optimize=True)
        return rgb.width, rgb.height, buffer.getvalue()


def _write_pdf(path: Path, objects: list[bytes]) -> None:
    offsets: list[int] = []
    with path.open("wb") as pdf:
        pdf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        for index, body in enumerate(objects, start=1):
            offsets.append(pdf.tell())
            pdf.write(f"{index} 0 obj\n".encode("ascii"))
            pdf.write(body)
            pdf.write(b"\nendobj\n")

        xref_offset = pdf.tell()
        pdf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        pdf.write(b"0000000000 65535 f \n")
        for offset in offsets:
            pdf.write(f"{offset:010d} 00000 n \n".encode("ascii"))
        pdf.write(
            b"trailer\n"
            + f"<< /Size {len(objects) + 1} /Root 1 0 R >>\n".encode("ascii")
            + b"startxref\n"
            + f"{xref_offset}\n".encode("ascii")
            + b"%%EOF\n"
        )
