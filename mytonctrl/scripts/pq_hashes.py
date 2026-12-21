# /// script
# requires-python = ">=3.9"
# dependencies = ["pycryptodome==4.7.0"]
# ///
"""Print SHA-512 of the ML-DSA-44 and SLH-DSA-SHA2-192s public keys derived from a 32 + 72 byte seed file."""

import hashlib
import io
import sys

from Crypto.PublicKey import MLDSA, SLHDSA

with open(sys.argv[1], "rb") as file:
    seeds = file.read()
if len(seeds) != 104:
    sys.exit(f"post-quantum seeds must be 104 bytes, got {len(seeds)}")
ml_dsa = MLDSA.construct(param_set=MLDSA.ML_DSA_44, seed=seeds[:32])
slh_dsa = SLHDSA.generate(
    param_set=SLHDSA.SLH_DSA_SHA2_192s, randfunc=io.BytesIO(seeds[32:]).read
)
print(hashlib.sha512(ml_dsa.pk).hexdigest())
print(hashlib.sha512(slh_dsa.pk).hexdigest())
