"""The name of each thing a build warns about, all in one place.

A warning's words are written for whoever reads them and change whenever they
can be said better. Its check is what it is about, and does not change:
two builds warning `the image ... has no caption` in different words
are still saying the same thing about the same picture,
and a comment left in the document for one is the comment for the other.

Each name is kebab-case and reads as what is wrong,
because it is printed on every comment the tool leaves,
where whoever reads the comment sees it.
Written out rather than derived from the member's name,
so a name read off a comment is one `rg` away from the code that warns it.

One name to a check: a warning said in two places, as the same thing,
shares one, and two different warnings never do.
"""

from enum import StrEnum, unique


@unique
class Check(StrEnum):
    """Which check a warning is from."""

    # Reading the document: `parse.py`.
    UNHANDLED_ELEMENT = "unhandled-element"
    SHIFT_ENTER_BLANK_SPACE = "shift-enter-blank-space"
    SHIFT_ENTER_BETWEEN_LINES = "shift-enter-between-lines"
    DATE_CHIP_WITHOUT_DATE = "date-chip-without-date"
    ARCHIVE_TODAY_SHORT_LINK = "archive-today-short-link"
    ARCHIVE_TODAY_LINK = "archive-today-link"
    OBJECT_NOT_A_PICTURE = "object-not-a-picture"
    SVG_LINE_NOT_SVG = "svg-line-not-svg"
    IMAGE_ROTATED = "image-rotated"
    SOURCE_LINE_WITHOUT_IMAGE = "source-line-without-image"
    IMAGE_STYLED_AS_HEADING = "image-styled-as-heading"
    UNFINISHED_TEXT = "unfinished-text"
    VIDEO_LINE_WITHOUT_VIDEO = "video-line-without-video"
    AUDIO_LINE_WITHOUT_AUDIO = "audio-line-without-audio"
    WARNING_LINE_WITHOUT_KIND = "warning-line-without-kind"
    CAPTION_STARTS_WITH_LABEL = "caption-starts-with-label"
    IMAGE_SOURCE_LABEL = "image-source-label"
    UNCROPPED_SOURCE_LABEL = "uncropped-source-label"
    IMAGES_SHARE_PARAGRAPH = "images-share-paragraph"
    TEXT_BESIDE_IMAGE = "text-beside-image"
    NO_HEADER = "no-header"
    LINE_BEFORE_HEADER = "line-before-header"
    LINE_BEFORE_TITLE = "line-before-title"
    HEADER_WITHOUT_FIELDS = "header-without-fields"
    VIDEO_CAPTION_UNREADABLE = "video-caption-unreadable"
    VIDEO_CAPTION_ENDS_BEFORE_START = "video-caption-ends-before-start"
    UNKNOWN_MODIFIER = "unknown-modifier"
    LABEL_UNDERLINE_RUNS_ON = "label-underline-runs-on"
    ETA_CREDIT_ORDER = "eta-credit-order"
    LABEL_PARTLY_LINKED = "label-partly-linked"
    HEADER_FIELD_RETIRED = "header-field-retired"
    HEADER_FIELD_UNKNOWN = "header-field-unknown"
    HEADER_FIELD_REPEATED = "header-field-repeated"
    NO_TITLE = "no-title"
    FOOTNOTE_UNREFERENCED = "footnote-unreferenced"
    SOCIAL_CARD_WITHOUT_PICTURE = "social-card-without-picture"
    CHART_LINE_NOT_UNDER_TABLE = "chart-line-not-under-table"
    CHART_KIND_UNKNOWN = "chart-kind-unknown"
    TABLE_NOT_A_CHART = "table-not-a-chart"
    CHART_PICTURE_NOT_DRAWN = "chart-picture-not-drawn"
    CHART_PICTURE_WITHOUT_SVG = "chart-picture-without-svg"
    LINKED_CHART_UNSAVED = "linked-chart-unsaved"
    LINKED_CHART_UNREAD = "linked-chart-unread"
    LINKED_CHART_NOT_DRAWN = "linked-chart-not-drawn"
    LINKED_CHART_NAMED_BY_CELLS = "linked-chart-named-by-cells"
    LINKED_CHART_UNTITLED = "linked-chart-untitled"
    CHART_UNTITLED = "chart-untitled"
    REFERENCE_UNREADABLE = "reference-unreadable"
    REFERENCE_LINE_NOT_UNDER_CHART = "reference-line-not-under-chart"
    REFERENCE_LINE_UNDER_UNDRAWN_CHART = "reference-line-under-undrawn-chart"

    # What a publication should have: `checks.py`.
    HEADER_FIELD_MISSING = "header-field-missing"
    HEADER_FIELDS_OUT_OF_ORDER = "header-fields-out-of-order"
    HEADER_FIELD_EMPTY = "header-field-empty"
    SOCIAL_CARD_WITHOUT_FILE = "social-card-without-file"
    HEADER_FIELD_UNFINISHED = "header-field-unfinished"
    SEO_DESCRIPTION_TOO_LONG = "seo-description-too-long"
    CONTRIBUTORS_MISSING_COMMA = "contributors-missing-comma"
    CONTRIBUTOR_CREDITED_BY_ADDRESS = "contributor-credited-by-address"
    HEADER_FIELD_OUTSIDE_HEADER = "header-field-outside-header"
    NOT_A_FIELD = "not-a-field"
    IMAGE_WITHOUT_DESCRIPTION = "image-without-description"
    ALT_TEXT_SAYS_IMAGE = "alt-text-says-image"
    CHART_WITHOUT_SVG = "chart-without-svg"
    IMAGE_WITHOUT_CAPTION = "image-without-caption"
    CREDIT_NOT_UNDERLINED = "credit-not-underlined"
    IMAGE_WITHOUT_CREDIT = "image-without-credit"
    FIGURE_FIELDS_OUT_OF_ORDER = "figure-fields-out-of-order"
    IMAGE_UNNAMED = "image-unnamed"
    LINK_TRACKING_TAG = "link-tracking-tag"
    PDF_PAGE_OUT_OF_RANGE = "pdf-page-out-of-range"
    URL_NOT_LINKED = "url-not-linked"
    LINK_TEXT_IS_URL = "link-text-is-url"
    LINK_TO_NO_SECTION = "link-to-no-section"
    SECTION_NAMED_IN_ITALICS = "section-named-in-italics"
    OPEN_SUGGESTIONS = "open-suggestions"
    OPEN_COMMENTS = "open-comments"

    # Public comments at a board meeting:
    # `parse.py`, `board_meeting.py`, and `board_meeting_card.py`.
    BOARD_FIELD_UNUSED = "board-field-unused"
    BOARD_WITHOUT_COMMENTS = "board-without-comments"
    BOARD_VIDEO_UNREADABLE = "board-video-unreadable"
    BOARD_VIDEO_NOT_FOUND = "board-video-not-found"
    BOARD_VIDEO_OF_ANOTHER_DAY = "board-video-of-another-day"
    BOARD_VIDEO_INCOMPLETE = "board-video-incomplete"
    COMMENT_LINE_MISSING = "comment-line-missing"
    COMMENT_TIME_UNREADABLE = "comment-time-unreadable"
    COMMENT_OUTSIDE_VIDEO = "comment-outside-video"
    CLIP_NOT_OF_YOUTUBE = "clip-not-of-youtube"
    CLIP_STARTS_ELSEWHERE = "clip-starts-elsewhere"
    SOCIAL_CARD_NOT_DRAWN = "social-card-not-drawn"

    # The publication's address: `site.py`.
    URL_UNDER_BRIEFS = "url-under-briefs"

    # Pictures: `images.py`.
    IMAGE_CHANGED = "image-changed"
    IMAGE_DIFFERS_FROM_SOURCE = "image-differs-from-source"
    IMAGE_SOURCE_DOWNLOAD_FAILED = "image-source-download-failed"
    IMAGE_SOURCE_SMALLER = "image-source-smaller"
    IMAGE_SOURCE_UNLIKE = "image-source-unlike"
    IMAGE_URIS_MISSING = "image-uris-missing"
    IMAGE_WITHOUT_URI = "image-without-uri"
    VECTOR_COPY_KEPT = "vector-copy-kept"
    VECTOR_COPY_MISSING = "vector-copy-missing"
    VECTOR_DOWNLOAD_FAILED = "vector-download-failed"
    VECTOR_CROP_FAILED = "vector-crop-failed"
    VECTOR_LOGO_FAILED = "vector-logo-failed"
    CHART_LOGO_FAILED = "chart-logo-failed"
    IMAGE_CROPS_TO_NOTHING = "image-crops-to-nothing"
    IMAGE_CROP_FAILED = "image-crop-failed"

    # Videos and posts: `embeds.py`.
    EMBED_NOT_LOOKED_UP = "embed-not-looked-up"
    EMBED_LOOKUP_FAILED = "embed-lookup-failed"
    EMBED_NOT_A_VIDEO = "embed-not-a-video"
    VIDEO_CAPTIONS_NOT_SHOWN = "video-captions-not-shown"
    VIDEO_WITHOUT_CAPTIONS = "video-without-captions"
    EMBED_DOWNLOAD_FAILED = "embed-download-failed"
    EMBED_FRAME_FAILED = "embed-frame-failed"
    EMBED_AVATAR_NOT_FOUND = "embed-avatar-not-found"
    EMBED_AVATAR_FAILED = "embed-avatar-failed"
    CLIP_NOT_SAVED = "clip-not-saved"
    VIDEO_CAPTIONS_DOWNLOAD_FAILED = "video-captions-download-failed"
    VIDEO_TOO_LARGE = "video-too-large"

    # The outputs: `build.py`, `emit/typst.py`, and `archive.py`.
    FFMPEG_MISSING = "ffmpeg-missing"
    VIDEO_FRAME_FAILED = "video-frame-failed"
    CODE_BLOCK_TOO_LARGE = "code-block-too-large"
    CODE_BLOCK_NEAR_LIMIT = "code-block-near-limit"
    FOOTNOTE_UNDEFINED = "footnote-undefined"
    ARCHIVE_FAILED = "archive-failed"
    ARCHIVE_UNREADABLE = "archive-unreadable"

    # The house style: `style.py`.
    EXTRA_SPACE_AFTER_SENTENCE = "extra-space-after-sentence"
    EXTRA_SPACE_BETWEEN_WORDS = "extra-space-between-words"
    SPACED_DASH = "spaced-dash"
    EM_DASH_IN_RANGE = "em-dash-in-range"
    EN_DASH_SETTING_OFF_PHRASE = "en-dash-setting-off-phrase"
    DOUBLE_HYPHEN_DASH = "double-hyphen-dash"
    HYPHEN_IN_RANGE = "hyphen-in-range"
    LIST_WITHOUT_OXFORD_COMMA = "list-without-oxford-comma"
    STRAIGHT_APOSTROPHE = "straight-apostrophe"
    ETA_WITH_ARTICLE = "eta-with-article"
    STATION_OR_STREET_NAME = "station-or-street-name"
    UNIT_NOT_ABBREVIATED = "unit-not-abbreviated"
    HYPHENATED_UNIT = "hyphenated-unit"
    SYMBOL_SPELLED_OUT = "symbol-spelled-out"
    FOOTNOTE_BEFORE_PUNCTUATION = "footnote-before-punctuation"
