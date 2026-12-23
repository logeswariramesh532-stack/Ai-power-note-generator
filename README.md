# AI-Powered Notes Generator

A modular, responsive Generative AI web application that converts any academic topic or question into structured, student-friendly study notes with definitions, explanations, tables, visual diagrams, examples, conclusions, verifiable references, and PDF export.

---

## Key Features

- **Clear 3-Step User Input Workflow:**
  1. Enter any academic topic or question (plus optional reference syllabus/paragraph text).
  2. Customize Academic Level, Explanation Depth, Tables, and Smart Adaptive vs. Custom Sections.
  3. Connect Google Gemini, OpenAI, Local Ollama, or any OpenAI-compatible AI provider and generate.
- **Topic-Adaptive 10-Section Output:**
  1. Introduction
  2. Definition & Key Terms
  3. Detailed Explanation (headings, subheadings, bullet points, tables)
  4. Types and Classifications *(adaptive)*
  5. Visualization Diagrams and Flowcharts *(adaptive — hierarchy, flowchart, block, cycle)*
  6. Working Principle *(adaptive)*
  7. Examples & Applications
  8. Advantages and Disadvantages *(adaptive)*
  9. Conclusion & Key Takeaways
  10. References *(verified URLs only; no fabricated links)*
- **Multiple Supported Export Formats:** Interactive Web View, Academic **PDF** (with embedded vector diagrams & shaded tables), **Markdown** (with Mermaid blocks), and **JSON** (`v1.0` schema). See [`docs/OUTPUT_FORMAT.md`](docs/OUTPUT_FORMAT.md).

---

## Project Structure

```
ai_notes_generator/
├── app.py                   # Flask server and REST endpoints
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template
├── docs/OUTPUT_FORMAT.md    # Supported notes output schema specification
├── core/
│   ├── validators.py        # Input validation & URL verification
│   ├── schema.py            # Schema normalization, adaptive numbering, Markdown export
│   ├── ai_service.py        # Gemini / OpenAI / Ollama integration
│   ├── diagram_renderer.py  # Pure-Python SVG + ReportLab PDF vector diagram engine
│   └── pdf_exporter.py      # Academic PDF generator (ReportLab)
├── templates/index.html     # Responsive web interface
├── static/
│   ├── css/styles.css       # Styling and mobile/print responsiveness
│   └── js/app.js            # Interactive workflow & export logic
└── tests/test_app.py        # Automated test suite
```

---

## Setup & Running Locally

1. **Activate the virtual environment and install dependencies:**
   ```powershell
   cd ai_notes_generator
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure an AI provider (optional `.env`, or enter key in the browser UI):**
   ```powershell
   copy .env.example .env
   ```
   Add `GEMINI_API_KEY` (get a free key at <https://aistudio.google.com/apikey>), `OPENAI_API_KEY`, or run local **Ollama** (`ollama serve`).

3. **Start the web application:**
   ```powershell
   python app.py
   ```
   Open <http://127.0.0.1:5000> in your browser.

4. **Run the automated test suite:**
   ```powershell
   pytest -v
   ```
