# File Editor

Run the local conversion viewer with the `file-editor` Conda environment:

```sh
conda env create -f environment.yml
conda activate file-editor
python run.py
```

The app opens at `http://127.0.0.1:8765`. Files are converted locally and downloaded through the browser, which uses its configured Downloads folder. A single successful output downloads directly; multiple outputs are bundled in a ZIP. To pick another location, enable the browser's “Ask where to save each file” setting.

The environment includes Pillow for raster images, FFmpeg for video/audio, CairoSVG for SVG/PDF, and ImageMagick for PSD and layered PSD output. Install Inkscape separately (for example, `brew install --cask inkscape`) to enable AI and non-SVG vector imports/exports. AI output uses a PDF-compatible `.ai` file, not a native Illustrator document; raster sources such as PSD are flattened. Conversion support depends on what the source format can represent; unsupported conversions are reported per file. SVG-to-PSD can retain SVG top-level groups as layers. Other vector-to-raster conversions are rasterized and therefore do not retain editable paths/layers.

Animated GIFs are grouped with video, can be converted to video without sound, and cannot be extracted as audio. Video files with audio can be converted to audio-only formats. Application-specific files such as CSP are categorized as vector/layered, but are shown without output choices when no installed converter can read them.
