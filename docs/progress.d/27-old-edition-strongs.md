### 2027-01-01 (Asia/Jerusalem) · Study Engine

Found why BSB Strong's showed no pill for a reader on the older 3,769-page BSB: since #25 the lookup only accepts the SHA-256 of the current 3,768-page PDF. Added Strong's sidecars for the pre-layout BSB (`library/strongs/bsb-pre-layout/`) and pre-layout verse maps for BSB and WEB, and listed every earlier published PDF hash in the Strong's index and the xref edition files. Unknown PDFs still get no study data. Stored books are not touched.

### 2027-01-01 later (Asia/Jerusalem) · Study Engine

Rebased onto main after #29 and kept #29's generalized lookup. Local upgrade check: an old 3,769-page BSB with a mark kept its PDF and showed the Strong's pill and card for "beginning" (H7225) and "created" (H1254), and a tap on Genesis 1:5 opened its cross-references. Earlier Hebrew/Greek editions are not covered because their sidecars would push the added data past 15 MB.
