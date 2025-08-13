from .fmod_ffi import ffi
def parse_version(num: int) -> tuple[int, int, int]:
    """
    Parse a packed version integer of the form:
        0xAAAABBCC
    where AAAA = product, BB = major, CC = minor.

    Args:
        num: Version number as an integer.

    Returns:
        (product, major, minor) as ints.
    """
    product = (num >> 16) & 0xFFFF
    major   = (num >> 8)  & 0xFF
    minor   = num         & 0xFF
    return product, major, minor


def pack_version(product: int, major: int, minor: int) -> int:
    """
    Pack product, major, minor ints into a single integer 0xAAAABBCC.
    """
    return (product << 16) | (major << 8) | minor

def as_void(val):
    """
    Convert None, a cffi pointer, or an int into a cffi void*.

    Accepted:
      - None -> ffi.NULL
      - cffi pointer -> cast to void*
      - int (address/handle) -> cast to void*

    Raises:
      TypeError if given anything else.

    Notes:
      - For structs: allocate them via cffi and pass the POINTER to that struct.
      - This does not manage lifetime; caller is responsible for keeping the object alive.
    """
    if val is None:
        return ffi.NULL

    # Is it a cffi object?
    try:
        t = ffi.typeof(val)
    except TypeError:
        t = None

    if t is not None:
        if t.kind == "pointer":
            return ffi.cast("void *", val)
        raise TypeError(
            f"as_void expected a pointer type; got cffi type kind={t.kind!r}"
        )

    # int → raw address or handle
    if isinstance(val, int):
        return ffi.cast("void *", val)

    raise TypeError(
        f"Cannot convert type {type(val).__name__} to void*"
    )