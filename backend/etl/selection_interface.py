# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import json
from pathlib import Path
from typing import Dict, Any
from typing import List
from ..core.file_scanner import FileScanner
from ..config.paths import PathConfig

class SelectionInterface:
    """Manages user selections and state"""
    
    def __init__(self, paths: PathConfig):
        self.scanner = FileScanner()
        self.paths = paths
        self.state = self.load_state()
        self.selections = {}
    
    def load_state(self) -> Dict[str, Any]:
        """Load previous selections from state file"""
        state_file = self.paths.get_state_file()
        if state_file.exists():
            try:
                with open(state_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def save_state(self) -> None:
        """Save current selections to state file"""
        try:
            with open(self.paths.get_state_file(), 'w') as f:
                json.dump(self.state, f)
        except Exception as e:
            print(f"Warning: Could not save state: {e}")
    
    def scan_directory_structure(self) -> List[str]:
        """Scan available school years"""
        if not self.paths.SCHOOL_YEARS_PATH.exists():
            print(f"⚠ Warning: Path {self.paths.SCHOOL_YEARS_PATH} does not exist")
            return []
            
        available_years = sorted([d.name for d in self.paths.SCHOOL_YEARS_PATH.iterdir() 
                                 if d.is_dir() and d.name.startswith('SY')])
        
        if not available_years:
            print(f"⚠ No school years found in {self.paths.SCHOOL_YEARS_PATH}")
        
        return available_years
    
    def get_semesters(self, school_year: str) -> List[str]:
        """Get available semesters"""
        year_path = self.paths.SCHOOL_YEARS_PATH / school_year
        if year_path.exists():
            return sorted([d.name for d in year_path.iterdir() if d.is_dir()])
        return []
    
    def get_departments(self, school_year: str, semester: str) -> List[str]:
        """Get available departments"""
        semester_path = self.paths.SCHOOL_YEARS_PATH / school_year / semester
        if semester_path.exists():
            return sorted([d.name for d in semester_path.iterdir() if d.is_dir()])
        return []
    
    def get_specializations(self, school_year: str, semester: str, department: str) -> List[str]:
        """Get available specializations"""
        dept_path = self.paths.SCHOOL_YEARS_PATH / school_year / semester / department
        if dept_path.exists():
            specializations = [d.name for d in dept_path.iterdir() if d.is_dir()]
            files = list(dept_path.glob('*.csv')) + list(dept_path.glob('*.xlsx'))
            if files or not specializations:
                specializations.insert(0, department)
            return specializations
        return []
    
    def prompt_user(self) -> Dict[str, Any]:
        """Interactive user prompts"""
        print("=" * 60)
        print("SUBJECT MATCHER ETL SYSTEM WITH STUDENT ID MATCHING")
        print("=" * 60)
        
        # Scan available data
        available_years = self.scan_directory_structure()
        
        if not available_years:
            print("❌ No school years found. Please check your data directory.")
            return {}
        
        # Select school year
        print("\n📁 Available School Years:")
        for i, year in enumerate(available_years, 1):
            print(f"  {i}. {year}")
        
        while True:
            try:
                year_idx = int(input(f"\nSelect school year (1-{len(available_years)}): "))
                if 1 <= year_idx <= len(available_years):
                    self.selections['school_year'] = available_years[year_idx - 1]
                    break
            except ValueError:
                print("Invalid input. Please enter a number.")
        
        # Select semester
        semesters = self.get_semesters(self.selections['school_year'])
        print("\n📁 Available Semesters:")
        for i, sem in enumerate(semesters, 1):
            print(f"  {i}. {sem}")
        
        while True:
            try:
                sem_idx = int(input(f"\nSelect semester (1-{len(semesters)}): "))
                if 1 <= sem_idx <= len(semesters):
                    self.selections['semester'] = semesters[sem_idx - 1]
                    break
            except ValueError:
                print("Invalid input. Please enter a number.")
        
        # Select department
        departments = self.get_departments(self.selections['school_year'], self.selections['semester'])
        print("\n🏛 Available Departments:")
        for i, dept in enumerate(departments, 1):
            print(f"  {i}. {dept}")
        
        while True:
            try:
                dept_idx = int(input(f"\nSelect department (1-{len(departments)}): "))
                if 1 <= dept_idx <= len(departments):
                    self.selections['department'] = departments[dept_idx - 1]
                    break
            except ValueError:
                print("Invalid input. Please enter a number.")
        
        # Select specialization if available
        specializations = self.get_specializations(
            self.selections['school_year'],
            self.selections['semester'],
            self.selections['department']
        )
        
        if len(specializations) > 1:
            print("\n📂 Available Specializations:")
            for i, spec in enumerate(specializations, 1):
                print(f"  {i}. {spec}")
            
            while True:
                try:
                    spec_idx = int(input(f"\nSelect specialization (1-{len(specializations)}): "))
                    if 1 <= spec_idx <= len(specializations):
                        self.selections['specialization'] = specializations[spec_idx - 1]
                        break
                except ValueError:
                    print("Invalid input. Please enter a number.")
        else:
            self.selections['specialization'] = self.selections['department']
        
        # Select processing mode
        print("\n⚙ Processing Mode:")
        print("  1. Single File")
        print("  2. Bulk Process (All Files)")
        
        while True:
            try:
                mode = int(input("\nSelect mode (1 or 2): "))
                if mode in [1, 2]:
                    self.selections['bulk_mode'] = (mode == 2)
                    break
            except ValueError:
                print("Invalid input. Please enter 1 or 2.")
        
        # Save state
        self.state.update({
            'last_school_year': self.selections['school_year'],
            'last_semester': self.selections['semester'],
            'last_department': self.selections['department'],
            'last_specialization': self.selections.get('specialization')
        })
        self.save_state()
        
        return self.selections
