"""Bounded presets; a profile never grants permissions."""
PRESETS = {
    'lightweight': {'tokens': 16000, 'model_requests': 6, 'search_requests': 4, 'browser_operations': 5, 'context_chars': 12000},
    'technical_research': {'tokens': 60000, 'model_requests': 12, 'search_requests': 12, 'browser_operations': 14, 'context_chars': 30000},
    'deep_research': {'tokens': 150000, 'model_requests': 24, 'search_requests': 30, 'browser_operations': 40, 'context_chars': 60000},
    'academic_research': {'tokens': 100000, 'model_requests': 18, 'search_requests': 24, 'browser_operations': 30, 'context_chars': 45000},
    'document_analysis': {'tokens': 75000, 'model_requests': 16, 'search_requests': 0, 'browser_operations': 0, 'context_chars': 40000},
    'software_engineering': {'tokens': 90000, 'model_requests': 20, 'search_requests': 12, 'browser_operations': 16, 'context_chars': 40000},
    'data_analysis': {'tokens': 75000, 'model_requests': 16, 'search_requests': 8, 'browser_operations': 8, 'context_chars': 40000},
    'fact_verification': {'tokens': 50000, 'model_requests': 14, 'search_requests': 15, 'browser_operations': 18, 'context_chars': 30000},
    'collaborative_research': {'tokens': 150000, 'model_requests': 24, 'search_requests': 30, 'browser_operations': 40, 'context_chars': 45000},
}


def profile(policy):
    return PRESETS[policy.intelligence_profile] if policy.intelligence_profile else {}
