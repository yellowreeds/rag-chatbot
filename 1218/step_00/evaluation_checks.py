"""Observable checks, not an automatic judge of factual truth."""

import re


def assess(case, answer, sources, trace, evidence_rank):
    normalized = [" ".join(source["text"].casefold().split()) for source in sources]
    citations = [int(value) for value in re.findall(r"\[(\d+)\]", answer)]
    missing_evidence = bool(re.search(
        r"\b(not (?:specified|provided|mentioned|available)|do not (?:specify|contain|provide)|"
        r"does not (?:specify|contain|provide)|no (?:information|supporting|evidence))\b|"
        r"명시.{0,8}않|제공.{0,8}않|정보.{0,8}없|근거.{0,8}없", answer.casefold()))
    # Heuristic text units, not a claim that every sentence is factual or supported.
    attached = re.sub(r"([.!?])\s*(\[\d+\])", r"\2\1", answer)
    units = [unit.strip() for unit in re.split(r"(?<=[.!?。])\s+|\n+", attached)
             if len(unit.strip()) > 12 and not unit.strip().endswith(":" )]
    uncited = sum(not re.search(r"\[\d+\]", unit) for unit in units)
    return {
        "Expected evidence found": evidence_rank is not None if case.get("expected") else None,
        "Expected evidence first": evidence_rank == 1 if case.get("expected") else None,
        "Duplicate passages": len(normalized) - len(set(normalized)),
        "Subject resolved in query": case["subject"].casefold() in trace["search_query"].casefold() if case.get("subject") else None,
        "Citation present": bool(citations) if case.get("expected") else None,
        "Citation IDs valid": all(1 <= number <= len(sources) for number in citations) if citations else None,
        "Uncited text units (heuristic)": uncited if case.get("expected") else None,
        "Source JSON leaked": bool(re.search(r'"(?:document_id|semantic_score|rerank_score|chunk)"\s*:', answer)),
        "Missing evidence acknowledged": missing_evidence if case.get("unanswerable") else None,
    }
