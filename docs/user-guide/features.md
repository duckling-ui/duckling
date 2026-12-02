# Features

Duckling provides a comprehensive set of features for document conversion.

## Pipeline modes (standard / VLM / ASR)

**Settings → Pipeline** selects the Docling processing pipeline:

| Mode | Best for |
|------|----------|
| **Standard** | Office documents, PDFs, HTML — OCR, tables, layout |
| **VLM** | PDFs and images where vision-language models improve understanding |
| **ASR** | Audio and video files (speech-to-text pipeline) |

When **VLM** is selected, choose a **VLM preset** matching your Docling installation. Custom VLM JSON is available via API when the server enables `allow_custom_vlm_config`.

## Advanced chunking controls

Chunking settings support docling-serve–aligned options (full set via API; core toggles in the UI):

- Chunker strategy (`hybrid` or `hierarchical`)
- Tokenizer selection
- Markdown table/image serialization in chunks
- Image placeholders in chunk text
- Optional `raw_text` field on chunk payloads

Enable chunking in **Settings → Chunking** or export RAG chunks from the export panel after conversion.

## Document Upload

### Drag-and-Drop

Simply drag files onto the drop zone for instant upload. The interface validates file types and shows upload progress.

<figure markdown="span">
  ![Dropzone Empty](/assets/screenshots/ui/dropzone-empty.png#only-dark){ loading=lazy } ![Dropzone Empty](/assets/screenshots/ui/dropzone-empty-light.png#only-light){ loading=lazy }
  <figcaption>The dropzone ready to receive files</figcaption>
</figure>

### URL Input

Convert documents directly from URLs without downloading them first:

1. Click the **URLs** tab above the drop zone
2. Paste one URL per line (a single line converts one document; several lines start a batch)
3. Click **Convert All**
4. The documents are downloaded and converted automatically

Supported URL features:

- Automatic file type detection from URL path
- Content-Type header detection for files without extensions
- Content-Disposition header support for filename extraction
- Same file type restrictions as local uploads
- **Automatic image extraction for HTML pages**: When converting HTML from URLs, Duckling automatically downloads all images referenced in the page and makes them available in the Image Preview Gallery

!!! tip "HTML Pages with Images"
    When you convert an HTML page (like a blog post or article), Duckling will:

    1. Download the HTML content
    2. Find all `<img>` tags and CSS background images
    3. Download each image from its source URL
    4. Embed the images as base64 data URIs in the HTML
    5. Save the images separately for preview and download

    This ensures that converted HTML documents include all their images, even when viewed offline.

!!! tip "Direct Links"
    Use direct download links, not web page URLs. For example:

    - ✅ `https://example.com/document.pdf`
    - ✅ `https://example.com/blog/article` (HTML pages work too!)
    - ❌ `https://example.com/view/document` (JavaScript-rendered content may not work)

### Multiple files and folders

Upload and convert more than one file (or a whole folder) from the same drop zone—no separate mode to enable:

1. Drag files onto the drop zone, click to choose a folder, or use **Choose files…** for loose files
2. Switch to the **URLs** tab and paste one URL per line when converting from the web
3. Monitor progress (a single job uses the standard progress view; several jobs show the multi-file progress summary)
4. Download results separately or together when batch conversion completes

#### Multiple URLs

The URL field is always a multi-line textarea:

1. Switch to the **URLs** tab
2. Paste one URL per line
3. Click **Convert All**

!!! info "Concurrent Processing"
    The job queue processes up to 2 documents simultaneously to prevent memory exhaustion.

## OCR (Optical Character Recognition)

Extract text from scanned documents and images.

### Supported Backends

| Backend | Description | GPU Support | Best For |
|---------|-------------|-------------|----------|
| **EasyOCR** | Multi-language, accurate | Yes (CUDA) | Complex documents |
| **Tesseract** | Classic, reliable | No | Simple documents |
| **macOS Vision** | Native Apple OCR | Apple Neural Engine | Mac users |
| **RapidOCR** | Fast, lightweight | No | Speed-critical |

### Automatic Backend Installation

Duckling can automatically install OCR backends when you select them:

1. Open **Settings** panel
2. Select an OCR backend from the dropdown
3. If the backend is not installed, you'll see an **Install** button
4. Click to automatically install via pip

<figure markdown="span">
  ![OCR Settings](/assets/screenshots/settings/settings-ocr.png#only-dark){ loading=lazy } ![OCR Settings](/assets/screenshots/settings/settings-ocr-light.png#only-light){ loading=lazy }
  <figcaption>OCR settings with backend selection</figcaption>
</figure>

!!! note "Installation Requirements"
    - **EasyOCR, OcrMac, RapidOCR**: Can be installed automatically via pip
    - **Tesseract**: Requires system-level installation first:
      - macOS: `brew install tesseract`
      - Ubuntu/Debian: `apt-get install tesseract-ocr`
      - Windows: Download from [GitHub releases](https://github.com/UB-Mannheim/tesseract/wiki)

<figure markdown="span">
  ![Tesseract Install Notice](/assets/screenshots/settings/settings-ocr-install.png#only-dark){ loading=lazy } ![Tesseract Install Notice](/assets/screenshots/settings/settings-ocr-install-light.png#only-light){ loading=lazy }
  <figcaption>Tesseract requires manual system installation</figcaption>
</figure>

The Settings panel shows the status of each backend:

- ✓ **Installed and ready** - Backend is available for use
- ⚠ **Not installed** - Click to install (pip-installable backends)
- ℹ **Requires system installation** - Follow manual installation instructions

### Language Support

28+ languages including:

- **European**: English, German, French, Spanish, Italian, Portuguese, Dutch, Polish, Russian
- **Asian**: Japanese, Chinese (Simplified/Traditional), Korean, Thai, Vietnamese
- **Middle Eastern**: Arabic, Hebrew, Turkish
- **South Asian**: Hindi

### OCR Options

| Option | Description |
|--------|-------------|
| Force Full Page OCR | Process entire page vs detected regions |
| GPU Acceleration | Use CUDA for faster processing (EasyOCR) |
| Confidence Threshold | Minimum confidence for results (0-1) |
| Bitmap Area Threshold | Minimum area ratio for bitmap OCR |

## Table Extraction

Automatically detect and extract tables from documents.

### Detection Modes

=== "Accurate Mode"

    - Higher precision detection
    - Better cell boundary recognition
    - Slower processing
    - Recommended for complex tables

=== "Fast Mode"

    - Faster processing
    - Good for simple tables
    - May miss complex structures

### Export Options

- **CSV**: Download individual tables as CSV files
- **Image**: Download table as PNG image
- **JSON**: Full table structure in API response

## Image Extraction

Extract embedded images from documents.

### Options

| Option | Description |
|--------|-------------|
| Extract Images | Enable image extraction |
| Classify Images | Tag images (figure, picture, etc.) |
| Generate Page Images | Create images of each page |
| Generate Picture Images | Extract pictures as files |
| Generate Table Images | Extract tables as images |
| Image Scale | Output scale factor (0.1x - 4.0x) |

### Image Preview Gallery

After conversion, extracted images are displayed in a visual gallery:

- **Thumbnail Grid**: View all images as thumbnails in a responsive grid
- **Hover Actions**: Quick access to view and download buttons on hover
- **Lightbox Viewer**: Click any image to view full-size in a modal
- **Navigation**: Use arrow buttons to browse through multiple images
- **Download**: Download individual images directly from the gallery or lightbox

<figure markdown="span">
  ![Image Gallery](/assets/screenshots/features/images-gallery.png#only-dark){ loading=lazy } ![Image Gallery](/assets/screenshots/features/images-gallery-light.png#only-light){ loading=lazy }
  <figcaption>Extracted images displayed as thumbnails</figcaption>
</figure>

<figure markdown="span">
  ![Image Lightbox](/assets/screenshots/features/images-lightbox.png#only-dark){ loading=lazy } ![Image Lightbox](/assets/screenshots/features/images-lightbox-light.png#only-light){ loading=lazy }
  <figcaption>Full-size image view with navigation</figcaption>
</figure>

!!! tip "Image Formats"
    All extracted images are saved as PNG format for maximum compatibility.

## Document Enrichment

Enhance your converted documents with advanced AI-powered features.

### Available Enrichments

| Feature | Description | Impact |
|---------|-------------|--------|
| **Code Enrichment** | Detect programming languages and enhance code blocks | Low |
| **Formula Enrichment** | Extract LaTeX from mathematical equations | Medium |
| **Picture Classification** | Classify images (figure, chart, diagram, photo) | Low |
| **Picture Description** | Generate AI captions for images | High |

### Configuration

Enable enrichments in the **Settings** panel under **Document Enrichment**:

1. Open Settings (gear icon)
2. Scroll to "Document Enrichment" section
3. Toggle desired features on/off
4. Settings are saved automatically

<figure markdown="span">
  ![Enrichment Settings](/assets/screenshots/settings/settings-enrichment.png#only-dark){ loading=lazy } ![Enrichment Settings](/assets/screenshots/settings/settings-enrichment-light.png#only-light){ loading=lazy }
  <figcaption>Document Enrichment settings panel</figcaption>
</figure>

!!! warning "Processing Time"
    Enrichment features, especially **Picture Description** and **Formula Enrichment**, can significantly increase processing time as they require additional AI model inference. A warning is displayed when these features are enabled.

<figure markdown="span">
  ![Enrichment Warning](/assets/screenshots/settings/settings-enrichment-warning.png#only-dark){ loading=lazy } ![Enrichment Warning](/assets/screenshots/settings/settings-enrichment-warning-light.png#only-light){ loading=lazy }
  <figcaption>Warning displayed when slow features are enabled</figcaption>
</figure>

### Code Enrichment

When enabled, code blocks in your documents are enhanced with:

- Automatic programming language detection
- Syntax highlighting metadata
- Improved code structure recognition

### Formula Enrichment

Extracts mathematical formulas and converts them to LaTeX:

- Inline equations: `$E = mc^2$`
- Display equations with proper formatting
- Better rendering in HTML and Markdown exports

### Picture Classification

Automatically tags images with semantic types:

- **Figure**: Diagrams, illustrations, schematics
- **Chart**: Bar charts, line graphs, pie charts
- **Photo**: Photographs, screenshots
- **Logo**: Brand logos, icons
- **Table**: Table images (separate from table extraction)

### Picture Description

Uses vision-language AI models to generate descriptive captions:

- Natural language descriptions of image content
- Useful for accessibility (alt text)
- Enhances searchability of documents
- Requires model download on first use

!!! note "Model Requirements"
    Picture Description requires downloading a vision-language model (~1-2GB). This happens automatically on first use but may take several minutes.

### Pre-Downloading Models

To avoid delays during document processing, you can pre-download enrichment models:

1. Open **Settings** panel
2. Scroll to **Document Enrichment** section
3. Find the **Pre-Download Models** area at the bottom
4. Click **Download** next to any model you want to pre-download

| Model | Size | Purpose |
|-------|------|---------|
| Picture Classifier | ~350MB | Image type classification |
| Picture Describer | ~2GB | AI image captions |
| Formula Recognizer | ~500MB | LaTeX extraction |
| Code Detector | ~200MB | Programming language detection |

!!! tip "Download Progress"
    A progress bar shows the download status. Models are cached locally after download, so you only need to download them once.

## RAG Chunking

Generate document chunks optimized for Retrieval-Augmented Generation.

### How It Works

1. Document is split into semantic chunks
2. Each chunk respects document structure
3. Chunks include metadata (headings, page numbers)
4. Undersized chunks can be merged

### Configuration

| Setting | Description | Default |
|---------|-------------|---------|
| Max Tokens | Maximum tokens per chunk | 512 |
| Merge Peers | Merge undersized chunks | true |

### Output Format

```json
{
  "chunks": [
    {
      "id": 1,
      "text": "Introduction to machine learning...",
      "meta": {
        "headings": ["Chapter 1", "Introduction"],
        "page": 1
      }
    }
  ]
}
```

## Export Formats

### Available Formats

| Format | Extension | Description |
|--------|-----------|-------------|
| **Markdown** | `.md` | Formatted text with headers, lists, links |
| **HTML** | `.html` | Web-ready format with styling |
| **JSON** | `.json` | Full document structure (lossless) |
| **Plain Text** | `.txt` | Simple text without formatting |
| **DocTags** | `.doctags` | Tagged document format |
| **DocLang** | `.dclg.xml` | AI-native XML document format |
| **Document Tokens** | `.tokens.json` | Token-level representation |
| **RAG Chunks** | `.chunks.json` | Chunks for RAG applications |

<figure markdown="span">
  ![Export Formats](/assets/screenshots/export/export-formats.png#only-dark){ loading=lazy } ![Export Formats](/assets/screenshots/export/export-formats-light.png#only-light){ loading=lazy }
  <figcaption>Available export formats with selection</figcaption>
</figure>

### Preview

The export panel shows a live preview of your converted content that updates as you switch between export formats.

#### Format-Specific Preview

- **Dynamic Content**: Preview automatically loads content for the selected export format
- **Format Badge**: Shows which format you're currently previewing
- **Content Caching**: Previously loaded formats are cached for instant switching

#### Rendered vs Raw Mode

For HTML and Markdown formats, toggle between rendered and raw views:

<figure markdown="span">
  ![Preview Toggle](/assets/screenshots/export/preview-toggle.png#only-dark){ loading=lazy } ![Preview Toggle](/assets/screenshots/export/preview-toggle-light.png#only-light){ loading=lazy }
  <figcaption>Toggle between Rendered and Raw preview modes</figcaption>
</figure>

=== "Rendered Mode"

    - **HTML**: Displays formatted HTML with styling, tables, and links
    - **Markdown**: Renders headers, bold/italic text, code blocks, and links
    - Best for reviewing the final visual appearance

    ![Markdown Rendered](/assets/screenshots/export/preview-markdown-rendered.png#only-dark){ loading=lazy } ![Markdown Rendered](/assets/screenshots/export/preview-markdown-rendered-light.png#only-light){ loading=lazy }

=== "Raw Mode"

    - Shows the actual source code/markup
    - HTML: View raw HTML tags and attributes
    - Markdown: View markdown syntax (# headers, **bold**, etc.)
    - Useful for copying content or debugging formatting issues

    ![Markdown Raw](/assets/screenshots/export/preview-markdown-raw.png#only-dark){ loading=lazy } ![Markdown Raw](/assets/screenshots/export/preview-markdown-raw-light.png#only-light){ loading=lazy }

#### Other Formats

- **JSON**: Automatically pretty-printed with proper indentation
- **Plain Text**: Displayed as-is
- **DocTags/DocLang/Tokens**: Raw format display

<figure markdown="span">
  ![JSON Preview](/assets/screenshots/export/preview-json.png#only-dark){ loading=lazy } ![JSON Preview](/assets/screenshots/export/preview-json-light.png#only-light){ loading=lazy }
  <figcaption>Pretty-printed JSON output</figcaption>
</figure>

## Conversion History

Access previously converted documents:

- View conversion status and metadata
- Re-download converted files
- Search history by filename
- View conversion statistics

### History Features

- **Search**: Find documents by filename
- **Filter**: Filter by status (completed, failed)
- **Export**: Download history as JSON
- **Reload Documents**: Click on completed history entries to reload the converted document without re-conversion
  - Documents are automatically stored on disk after conversion
  - Full document structure is preserved and can be reloaded instantly
- **Content deduplication**: Same file with identical settings reuses stored output
- **Generate Chunks Now**: When no RAG chunks exist, generate them on demand using current chunking settings (no re-conversion needed)
  - Conversions with matching file content and document-affecting settings (OCR, tables, images) complete instantly from cache
  - Outputs are stored once in a content-addressed store and shared via symlinks

### Statistics Panel

A dedicated slide-in panel for full conversion analytics. Open via the **Statistics** button in the header or the **View full statistics** link in the History panel.

**Overview:**

- Total conversions, success/failed counts, success rate
- Average processing time and queue depth

**Storage usage:**

- Uploads, outputs, and total storage

**Breakdowns:**

- Input formats, OCR backends, output formats
- Performance devices (CPU/CUDA/MPS), source types
- Error categories
- Chunking-enabled count

**Extended metrics:**

- **System**: Hardware type (CPU/CUDA/MPS), CPU count, current CPU usage (Duckling backend process), GPU info
- **Throughput**: Average pages/sec and pages/sec per CPU
- **Conversion time distribution**: Median, 95th, and 99th percentile
- **Pages/sec over time**: Chart showing throughput over conversion history
- **Performance by config**: Pages/sec and conversion time by hardware, OCR backend, and image classifier

---

## Appearance and Keyboard Shortcuts

### Light and Dark Theme

Use the sun/moon button in the header to switch between the light and dark themes. Your choice is saved in the browser. Until you choose, Duckling follows your operating system's light/dark setting.

### Keyboard Shortcuts

![Keyboard Shortcuts](/assets/screenshots/ui/shortcuts-dialog.png#only-dark){ loading=lazy } ![Keyboard Shortcuts](/assets/screenshots/ui/shortcuts-dialog-light.png#only-light){ loading=lazy }

Press `?` or use the keyboard button in the header to see the list. Shortcuts work when you are not typing in a field and no panel is open.

| Key | Action |
|-----|--------|
| `?` | Show keyboard shortcuts |
| `S` | Open settings |
| `H` | Open history |
| `T` | Open statistics |
| `D` | Open documentation |
| `M` | Switch between light and dark theme |
| `U` | Go to file upload |
| `L` | Go to URL input |
| `N` | Start a new conversion (after a conversion finishes or fails) |
| `Esc` | Close the open panel or dialog |

Single-key shortcuts can be turned off with the switch in the shortcuts dialog; `?` keeps working so you can turn them back on.
