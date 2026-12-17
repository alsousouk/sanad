from app import rag

def test_chunks_overlap_and_keep_page():
    out = rag.chunk(["", " ".join(map(str, range(500)))], "a.pdf")
    assert [c["page"] for c in out] == [2, 2]
    assert out[1]["text"].split()[0] == "250"

def test_sparse_counts_terms():
    idx, val = rag.sparse("Haus haus Baum")
    assert len(idx) == 2 and sorted(val) == [1.0, 2.0]
