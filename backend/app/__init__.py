import os

# numpy's maths libraries reserve buffers for every CPU core (about 225 MB here). One person at a time needs one thread;
# this is what lets meaning-based search run on a small laptop. Must happen before anything imports numpy.
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")
