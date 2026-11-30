import barcode
from barcode.writer import ImageWriter

# First 12 digits of Milky Mist Paneer barcode.
# The library automatically calculates the check digit.
barcode_number = "890408330002"

ean = barcode.get(
    "ean13",
    barcode_number,
    writer=ImageWriter()
)

filename = ean.save(
    "test_ean13",
    options={
        "module_width": 0.4,
        "module_height": 25,
        "quiet_zone": 6.5,
        "font_size": 12,
        "dpi": 300,
        "write_text": True
    }
)

print("Generated image:", filename)
print("Expected barcode:", ean.get_fullcode())