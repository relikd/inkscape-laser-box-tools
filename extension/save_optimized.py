from pathlib import Path

import inkex

SCOUR_OPTIONS = (
    '--tab=Options',
    '--set-precision=8',
    '--simplify-colors=true',
    '--style-to-xml=true',
    '--group-collapsing=false',
    '--create-groups=false',
    '--keep-editor-data=false',
    '--keep-unreferenced-defs=false',
    '--renderer-workaround=false',
    '--strip-xml-prolog=false',
    '--remove-metadata=true',
    '--enable-comment-stripping=true',
    '--embed-rasters=true',
    '--enable-viewboxing=false',
    '--line-breaks=true',
    '--indent=space',
    '--nindent=1',
    '--strip-xml-space=true',
    '--enable-id-stripping=true',
    '--shorten-ids=false',
    '--protect-ids-noninkscape=true',
    '--scour-version=0.31',
    '--scour-version-warn-old=true',
)


def export_optimized(infile: str, outfile: str) -> None:
    from output_scour import ScourInkscape  # noqa: PLC0415
    ScourInkscape().run((*SCOUR_OPTIONS, infile), outfile)


class SaveOptimized(inkex.EffectExtension):
    def has_changed(self, _ret: None) -> bool:  # noqa: PLR6301
        return False

    def effect(self) -> None:
        fname = self.document_path()
        doc = self.document
        if not fname or not doc:
            return

        # save current changes in new temp-file
        tmp_file = fname + '_optim.svg'
        if isinstance(doc, bytes):
            Path(tmp_file).write_bytes(doc)
        elif isinstance(doc, str):
            Path(tmp_file).write_text(doc, 'utf8')
        else:
            doc.write(tmp_file)

        # optimize temp-file
        export_optimized(tmp_file, tmp_file)


if __name__ == '__main__':
    SaveOptimized().run()
