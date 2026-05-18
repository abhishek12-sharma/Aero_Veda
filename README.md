# Aero-Veda
<<<<<<< HEAD

Aero-Veda now combines:

- your herbal image dataset from `/Users/abhisheksharma/herbel dataset.zip`
- plant details from the supplied PDF guides

The app shows searchable plant records with:

- English, Hindi, and Punjabi names
- plant code and scientific name
- medicinal use areas
- preparation guidance
- first-aid or immediate-use notes
- sample images and image counts from your dataset

## Data Sources

- Image dataset: `dataset/herbel dataset/`
- Plant metadata: `app/data/plant_metadata.csv`
- Source PDFs copied into: `sources/`

## Run

```bash
cd /Users/abhisheksharma/Documents/Aero_Veda
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open: `http://127.0.0.1:8000`

## Search Examples

- `dalchini`
- `भांग`
- `sciatica`
- `joint pain`
- `Nyctanthes`
- `cough`

## Notes

- The metadata was integrated from the three provided PDF sheets.
- One dataset class, `पत्थर चिटा`, did not have a clear matching detailed row in the supplied PDFs, so it is kept with a placeholder note until you provide a matching record.
=======
herbal medicinal plant Info.....
>>>>>>> e0f261c2f17fb5656ed1124ef8528f9650c12c6d
