from astropy.io import fits


def data_origin(header: fits.Header) -> str:
    """Detect whether data came from raw camera, IDL pipeline_OLD, or Python."""
    if "COMMENT" not in header:
        return "raw"
    if any(".pro" in str(c) for c in header["COMMENT"]):
        return "IDL"
    return "Python"
