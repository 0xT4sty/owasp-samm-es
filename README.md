# OWASP SAMM en español (es-ES)

Traducción al español del modelo [OWASP SAMM](https://owaspsamm.org/) (Software Assurance Maturity Model) v2, junto con las herramientas para generarla y para producir la hoja de cálculo de evaluación en español.

## Contenido

| Ruta | Descripción |
|------|-------------|
| `model/` | Los 302 ficheros YAML del modelo traducidos al español, replicando la estructura de [`owaspsamm/core`](https://github.com/owaspsamm/core) (compatible con su configuración de Crowdin: `/es/%original_path%/%original_file_name%`). |
| `translate.py` | Script que descarga el modelo original (rama `develop`) y lo traduce con la API de Claude. |
| `generate_spreadsheet.py` | Genera `SAMM_spreadsheet_ES.xlsx`, la hoja de evaluación en español. Adaptación de [`owaspsamm/toolbox-spreadsheet`](https://github.com/owaspsamm/toolbox-spreadsheet). |
| `resources/` | Plantilla oficial de la hoja de cálculo y diccionario EN→ES de sus textos estáticos. |

## Releases

Cada release publica los mismos artefactos que el [repositorio oficial](https://github.com/owaspsamm/core/releases), en español:

- **`SAMM_spreadsheet_ES.xlsx`** — hoja de cálculo de evaluación (entrevista, scorecard y hoja de ruta).
- **`samm-es.tar.gz`** — el modelo traducido en YAML.

Las releases se generan automáticamente al publicar un tag `v*` (p. ej. `v2.1.1-es.1`). El esquema de versiones es `v<versión del modelo upstream>-es.<revisión de la traducción>`.

## Uso

```bash
pip install -r requirements.txt

# Re-traducir el modelo (requiere ANTHROPIC_API_KEY en el entorno o en .env)
python translate.py                      # modelo por defecto: claude-haiku-4-5
python translate.py --model claude-sonnet-4-6 --force

# Generar la hoja de cálculo en español
python generate_spreadsheet.py --version v2.1.1-es.1
```

Notas sobre la hoja de cálculo:

- Los nombres de las pestañas se mantienen en inglés porque las fórmulas entre hojas los referencian literalmente.
- Los valores de los desplegables demográficos de la hoja *Benchmark* se mantienen en inglés por compatibilidad con el [sistema de benchmarking de OWASP](https://owaspsamm.org/benchmark/).

## Corregir traducciones

Edita directamente los YAML de `model/`. Solo deben cambiar los valores de los campos traducibles: los `id`, GUID y la estructura han de permanecer idénticos al modelo original.

## Licencia

Este trabajo deriva de OWASP SAMM, © OWASP Foundation, y se distribuye bajo la misma licencia [Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
