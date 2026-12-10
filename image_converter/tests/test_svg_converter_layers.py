import tempfile
import subprocess
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from svg_converter import _svg_layers


SVG = b"""<svg xmlns="http://www.w3.org/2000/svg"
    xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
    width="20" height="20" viewBox="0 0 20 20">
  <g id="red" inkscape:groupmode="layer" inkscape:label="Red">
    <rect width="20" height="20" fill="red"/>
  </g>
  <g id="blue" inkscape:groupmode="layer" inkscape:label="Blue">
    <circle cx="10" cy="10" r="5" fill="blue"/>
  </g>
</svg>"""


class SvgConverterLayerTests(unittest.TestCase):
    def test_svg_layers_isolate_named_top_level_groups(self):
        with tempfile.TemporaryDirectory() as temp:
            svg_file = Path(temp) / "layers.svg"
            svg_file.write_bytes(SVG)

            layers = _svg_layers(svg_file)

        self.assertEqual([layer.name for layer in layers], ["Red", "Blue"])
        for selected_index, layer in enumerate(layers):
            root = ET.fromstring(layer.svg_data)
            groups = list(root)
            self.assertNotEqual(groups[selected_index].get("style"), "display:none")
            self.assertEqual(
                groups[1 - selected_index].get("style"),
                "display:none"
            )

    def test_psd_output_keeps_named_layers(self):
        with tempfile.TemporaryDirectory() as temp:
            svg_file = Path(temp) / "layers.svg"
            svg_file.write_bytes(SVG)
            output_file = Path(temp) / "layers.psd"
            from svg_converter import SVGConverter

            converter = SVGConverter.__new__(SVGConverter)
            converter.output_format = _Value("PSD")
            converter.destination = _Value(temp)
            converter.dpi = _Value(72)

            converter.convert_one(svg_file)

            result = subprocess.run(
                ["magick", "identify", "-format", "%l\\n", str(output_file)],
                check=True,
                capture_output=True,
                text=True
            )
            self.assertEqual(
                result.stdout.splitlines(),
                ["", "Red", "Blue"]
            )


class _Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


if __name__ == "__main__":
    unittest.main()
