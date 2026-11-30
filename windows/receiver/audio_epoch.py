"""Audio UDP sequence and discontinuity marker; caller holds sender lock."""
FLAG_AUDIO_EPOCH = 0x02


class AudioEpoch:
    def __init__(self):
        self.sequence = 0
        self.pending = True

    def reset(self):
        self.pending = True

    def reserve(self):
        """Consume an ID even if an already encoded datagram fails to send."""
        self.sequence = (self.sequence + 1) & 0xFFFFFFFF

    def sent(self):
        self.pending = False
