# All supported file formats

Keep the existing `Korean.jpg` and DWG. Upload these additional files through Documents:

| Format | Sample | Purpose |
|---|---|---|
| TXT | NX200-overview.txt | Previous workshop's fictional camera manual |
| PDF | Manufacturing_Process_Quality_Standard.pdf | Previous project reference with native text |
| DOCX | Manufacturing_Equipment_Verification_Report.docx | Paragraphs and tables from the earlier project |
| XLSX | Manufacturing_Quality_Inspection_Checklist.xlsx | Worksheet/cell references |
| HWP | Seminar_Plan.hwp | A copy of a genuine local seminar plan |
| HWPX | EMG_Feature_Review.hwpx | A genuine local Korean EMG review document |
| PNG | Literature_Page.png | First page of the reference PDF as a whole-page image |
| PDF scan | Literature_Scanned.pdf | Same first page as an image-only PDF, without a text layer |
| JPEG | Korean-alias.jpeg | Byte-identical copy of Korean.jpg under the other supported JPEG extension |

Sources are copied, not renamed or moved. `sample_manifest.json` records provenance, hashes and local parser checks. The HWPX comes from your local Miraclare/Balansee documents; it was not present among the earlier workshop sample files. The PNG and scanned PDF are derived from the previous PDF. Reference claims are document content for extraction testing, not independently verified technical or clinical conclusions.

## In the app

1. Upload the nine new samples and choose Process. Your original JPG and DWG can remain in the library.
2. Confirm all eleven files are prepared and searchable. In particular, inspect each file's Text preview and Passages; a question answered from another copy does not prove that file processed correctly.
3. For the scanned PDF, automatic detection should invoke Qwen. Images use whole-image reading; DWG keeps its 21-region method.
4. To use the extended test set with the Validation button, run this from `steps/combine`:

```sh
cp ../../files/validation_questions_all_formats.json validation_questions.json
```

5. Open Validation and select Run validation. The expanded set contains 16 questions, including the six drawing checks. Results stay under `data/validation`.

Alternatively, keep the button's current question set and run the extended file from the terminal:

```sh
python final_validation.py --questions ../../files/validation_questions_all_formats.json
```

The PNG, scanned PDF and native PDF share content, and JPG/JPEG are identical. Retrieval can legitimately cite another copy. Use Documents to check format-specific processing, then review citations and source locations for the combined-library test. Expected-term checks are indicators rather than correctness grades. Questions on other files are in English or Korean as appropriate.

Native extraction was checked locally for TXT, PDF, DOCX, XLSX, HWP and HWPX. The scan was checked to contain an image and no native text. Live Qwen processing and model answers must still be tested in the app. No new libraries are needed.
