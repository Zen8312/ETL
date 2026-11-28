# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

from pathlib import Path
from .subject_matcher_etl import SubjectMatcherETL
from ..config.paths import PathConfig

def quick_process(school_year=None, semester=None, department=None, specialization=None, apply_id_matching=False):
    """
    Quick process with predefined parameters
    Example: quick_process('SY 2021-2022', 'FIRST SEMESTER', 'CCS', apply_id_matching=True)
    """
    if not all([school_year, semester, department]):
        print("Please provide school_year, semester, and department")
        return None
    
    paths = PathConfig()
    paths.ensure_directories()
    
    selections = {
        'school_year': school_year,
        'semester': semester,
        'department': department,
        'specialization': specialization or department,
        'bulk_mode': True
    }
    
    etl = SubjectMatcherETL()
    
    if apply_id_matching:
        print("Note: For quick process with ID matching, you'll still need to select the ID reference file interactively.")
    
    return etl.run_etl(selections, paths)
