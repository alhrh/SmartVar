# Third-party source notices

The real dataset contains modified Java source excerpts. SmartVar selected the declaration and use lines, enclosing method, and enclosing type, then masked the local variable and stripped comments from the model contexts. The dataset preparation and modifications were recorded on 2026-12-06. Each case contains its exact upstream file, revision and line URL. The [source notices](licenses/source-notices.json) preserve the leading upstream headers separately from the prompts.

| Upstream source | License for the excerpts | Included notices |
| --- | --- | --- |
| Apache Commons Lang | Apache License 2.0 | [License](licenses/commons-lang/LICENSE.txt), [NOTICE](licenses/commons-lang/NOTICE.txt) |
| Apache Commons IO | Apache License 2.0 | [License](licenses/commons-io/LICENSE.txt), [NOTICE](licenses/commons-io/NOTICE.txt) |
| Google Gson | Apache License 2.0 | [License](licenses/gson/LICENSE) |
| jsoup | MIT | [Copyright and license](licenses/jsoup/LICENSE) |
| JFreeChart | GNU LGPL 2.1 or later | [License](licenses/jfreechart/licence-LGPL.txt) and copyright notices in the source headers |

The respective upstream licenses apply to the original and adapted excerpts. The pinned URLs in the dataset identify the source form at each upstream revision. The files listed above are the license and notice texts from those revisions. No upstream binaries are included.

JavaParser Core 3.26.3 is obtained separately. Its Maven artifact metadata lists LGPL 3.0 and Apache License 2.0. The dependency binary is absent from this repository. [JavaParser source and licenses](https://github.com/javaparser/javaparser/tree/javaparser-parent-3.26.3)
