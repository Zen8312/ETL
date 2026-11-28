# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

from pathlib import Path
from typing import List, Optional, Dict, Any, Union

class FileScanner:
    """Scans and manages file selections"""
    
    def __init__(self, base_path: Optional[Path] = None):
        """
        Initialize FileScanner with optional base path
        
        Args:
            base_path: Base path for scanning (defaults to None, will be provided in methods)
        """
        self.base_path: Optional[Path] = base_path
        self.available_years: List[str] = []
        self.available_semesters: List[str] = []
        self.available_departments: List[str] = []
        self.available_specializations: Dict[str, List[str]] = {}
    
    def scan_directory_structure(self, base_path: Optional[Path] = None) -> List[str]:
        """Scan the school_years directory structure"""
        scan_path = base_path or self.base_path
        
        if scan_path is None:
            print("⚠ Warning: No base path provided for scanning")
            return []
            
        if not scan_path.exists():
            print(f"⚠ Warning: Path {scan_path} does not exist")
            return []
            
        # Get all school years
        self.available_years = sorted([d.name for d in scan_path.iterdir() 
                                      if d.is_dir() and d.name.startswith('SY')])
        
        if not self.available_years:
            print(f"⚠ No school years found in {scan_path}")
        
        return self.available_years
    
    def get_semesters(self, school_year: str, base_path: Optional[Path] = None) -> List[str]:
        """Get available semesters for a school year"""
        scan_path = base_path or self.base_path
        
        if scan_path is None:
            print("⚠ Warning: No base path provided")
            return []
            
        year_path = scan_path / school_year
        
        if year_path.exists():
            self.available_semesters = sorted([d.name for d in year_path.iterdir() 
                                             if d.is_dir()])
        return self.available_semesters
    
    def get_departments(self, school_year: str, semester: str, base_path: Optional[Path] = None) -> List[str]:
        """Get available departments for a school year and semester"""
        scan_path = base_path or self.base_path
        
        if scan_path is None:
            print("⚠ Warning: No base path provided")
            return []
            
        semester_path = scan_path / school_year / semester
        
        if semester_path.exists():
            self.available_departments = sorted([d.name for d in semester_path.iterdir() 
                                               if d.is_dir()])
        return self.available_departments
    
    def get_specializations(self, school_year: str, semester: str, department: str, 
                           base_path: Optional[Path] = None) -> List[str]:
        """Get available specializations (sub-departments)"""
        scan_path = base_path or self.base_path
        
        if scan_path is None:
            print("⚠ Warning: No base path provided")
            return []
            
        dept_path = scan_path / school_year / semester / department
        
        if dept_path.exists():
            specializations = [d.name for d in dept_path.iterdir() 
                             if d.is_dir() and d.name != department]
            # Also include the department itself if it has files
            files = (
                list(dept_path.glob('*.csv'))
                + list(dept_path.glob('*.xlsx'))
                + list(dept_path.glob('*.xls'))
                + list(dept_path.glob('*.xlsm'))
            )
            if files or not specializations:
                specializations.insert(0, department)
            self.available_specializations[department] = specializations
            return specializations
        
        return []
    
    def get_files_to_process(
        self, 
        school_years_path: Optional[Path] = None,
        school_year: Optional[str] = None,
        semester: Optional[str] = None,
        department: Optional[str] = None,
        specialization: Optional[str] = None,
        bulk_mode: bool = True
    ) -> List[Path]:
        """Get all files to process based on selections"""
        # Use provided path or stored base_path
        scan_path = school_years_path or self.base_path
        
        # Check for missing required parameters
        if scan_path is None:
            print("⚠ No path provided for file scanning")
            return []
        
        if school_year is None or semester is None or department is None:
            print("⚠ Missing required parameters (school_year, semester, or department) for file scanning")
            return []
        
        # Build target path
        if specialization and specialization != department:
            target_path = scan_path / school_year / semester / department / specialization
        else:
            target_path = scan_path / school_year / semester / department
            
        if not target_path.exists():
            print(f"⚠ Path does not exist: {target_path}")
            return []
            
        files = (
            list(target_path.glob('*.csv'))
            + list(target_path.glob('*.xlsx'))
            + list(target_path.glob('*.xls'))
            + list(target_path.glob('*.xlsm'))
        )
        
        return sorted(files)  # Always return sorted files
