# Design

## Context

`normalization.normalized_name(name, moment, taken)` builds every normalized name: `{moment:%Y%m%d-%H%M%S}[-N].{stem}{ext.lower()}`. It is called for rename proposals (`build_lists`), for format fixes (`format_fix`, with the prefix date as `moment`) and for the name `rename_media_file` requires (`required_name`, which then builds a `NameRule` from the expected name by splitting off `prefix` and `rest` at the first dot after the prefix). A name whose part after the prefix holds no dot (`20200501-120000.JPG`) is never a format fix, and `required_name` refuses it (`_prefixed_original`, the "no extension after its date prefix" error).

## Goals / Non-Goals

**Goals:**
- One place decides the short form, so proposals, format fixes and the rename check always agree.

**Non-Goals:**
- Other phone patterns (`IMG_20261202_230315`, `VID_…`, `20261202_230315_001`, `PXL_…`): they keep their stem.
- A tolerance of a second or more between the stem date and the capture date: an exact match is required, anything else keeps the stem and shows the difference.

## Decisions

**D1. The rule lives in `normalized_name`.** After the stem is normalized, if the extension is not empty and `stem == f"{moment:%Y%m%d_%H%M%S}"`, the name is `{prefix}[-N]{ext.lower()}` (the extension keeps its leading dot), otherwise the current form. Comparing after normalization means mojibake repair and whitespace runs are handled first, like every other stem. Alternative: a separate check in `build_lists` only. Rejected: format fixes and `rename_media_file` would then disagree with the proposals.

**D2. `NameRule` keeps its shape; `rest` becomes the part after the dot that follows the prefix or its suffix.** For the short form the expected name is `20261202-230315.jpg`; splitting at the first dot after the prefix gives `rest = "jpg"`, and the existing `-N` pattern `prefix-N.rest` accepts `20261202-230315-1.jpg`. Today's split (`expected[len(prefix):].split(".", 1)[1]`) already yields this, so the change only needs a test that pins it, not new code.

**D3. Old-rule names turn into format fixes without special code.** `format_fix` calls `normalized_name(rest, prefix_date, …)` with `rest = "20261202_230315.jpg"`, so D1 alone makes `20261202-230315.20261202_230315.jpg` a fix to `20261202-230315.jpg`. The short result has no dot after its prefix, so it is never offered again: the lists converge.

**D4. No extension, no short form.** `20261202_230315` would shorten to the bare prefix `20261202-230315`, which is not a prefixed name at all (`_DATE_PREFIX` needs a dot) and would become a rename candidate again. Keeping the stem avoids that loop.

## Risks / Trade-offs

- [A camera whose clock is a second off from its file name never gets the short form] → Intended: the long form keeps both values visible, which matches the clock review in the user's TODO.
- [Many existing old-rule names appear at once as format fixes] → They are listed in path order and applied in reviewed batches like any other format fix; `format_fixes_total` shows how many there are.
- [Short names lose the original name] → It is recoverable apart from the extension case: `yyyyMMdd_HHmmss.<ext>`, with the date taken from the prefix.
