"""What torch's safe loader may build when it opens piper-sample-generator's voice file (checked by checksum
first): the voice model's own layer classes, torch's layers, and weight norm. Nothing else can run."""
import builtins

import torch


def allowed_globals():
    import torch.nn as nn
    import piper_train.vits.attentions as a
    import piper_train.vits.models as m
    import piper_train.vits.modules as mo
    from torch.nn.utils.weight_norm import WeightNorm
    out = set()
    for mod in (m, mo, a, nn):
        out |= {v for v in vars(mod).values() if isinstance(v, type) and issubclass(v, torch.nn.Module)}
    out |= {WeightNorm, builtins.getattr}
    return list(out)
