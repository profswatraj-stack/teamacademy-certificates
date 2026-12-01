# Team Academy Certificate Verification and Issuing

## Supported course codes

The course catalogue is maintained in `courses.json`:

| Course code | Course name | Badge file |
|---|---|---|
| `AIBP` | Certified AI Business Practitioner | `badges/AIBP.png` |
| `MAEXCEL` | Microsoft Advanced Excel | `badges/MAEXCEL.png` |
| `CHQ` | Certified Professional in Healthcare Quality | `badges/CHQ.png` |
| `JAVA` | Certified JAVA Programmer | `badges/JAVA.png` |
| `PMP` | PMI Authorised PMP Exam Prep Course | `badges/PMP.png` |
| `POWERBI` | Microsoft Power BI Data & Business Analyst | `badges/POWERBI.png` |
| `PYTHON` | Certified Python Specialist | `badges/PYTHON.png` |
| `P6` | Certified Planning Engineer with Primavera P6 | `badges/P6.png` |

`MSO` is retained as a legacy code for previously issued Microsoft Office certificates.

## Issuing a certificate

Add a row to `input/completions.csv` using these columns:

```csv
student,course_code
Student Name,AIBP
```

The course title is taken from `courses.json`, so it does not need to be typed into the CSV. The existing `course_name` CSV column is still accepted for backward compatibility, but the catalogue title takes priority.

Commit the CSV change to GitHub. The `Issue certificates` workflow will generate the PDF and JPG, update `docs/data/certificates.json`, and commit the generated files.

## Adding or replacing a course badge

Upload the image to `badges/` using the exact filename configured for that course. PNG with a transparent background is recommended. The badge is placed in the certificate's badge area and the verification QR code is placed below it. If a badge file is not present yet, the original badge printed on `certificate.jpg` remains visible and the certificate can still be generated.

Uploading a badge or updating `courses.json` triggers the workflow. Existing certificates in the verification registry are regenerated with their original certificate IDs and issue dates, so a newly uploaded badge is applied to previously issued certificates too.

## Adding another course later

1. Add a unique course code and its display name to the `courses` object in `courses.json`.
2. Add the corresponding badge image to `badges/` and set its relative path in `courses.json`.
3. Use the new code in `input/completions.csv`.

Do not change an existing course code after certificates have been issued, because the code is part of the certificate ID.
