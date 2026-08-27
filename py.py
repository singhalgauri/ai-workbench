def bsf(number):
    """
    Calculate the bit-scan-forward (BSF) of a non-zero integer.
    The BSF function returns the position of the least significant set bit (1) in the binary representation of the number.

    Args:
    number (int): A non-zero integer whose BSF is to be calculated.

    Returns:
    int: The position of the least significant set bit, with the least significant bit at position 0.
    """
    if number == 0:
        raise ValueError("Input number must be non-zero.")
    
    position = 0
    while number & 1 == 0:
        number >>= 1
        position += 1
    
    return position