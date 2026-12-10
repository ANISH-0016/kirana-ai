import io,wave
import pytest
from backend.voice import validate_audio,Turn
def test_invalid_audio():
    for value in (b'',b'not audio',b'x'*2_000_001):
        with pytest.raises(ValueError):validate_audio(value)
def test_duration_and_format():
    for seconds in (0,1,31):
        out=io.BytesIO()
        with wave.open(out,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0\0'*16000*seconds)
        if seconds==1:validate_audio(out.getvalue())
        else:
            with pytest.raises(ValueError):validate_audio(out.getvalue())
