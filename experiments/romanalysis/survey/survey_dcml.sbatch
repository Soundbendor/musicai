#!/bin/bash
#SBATCH -A soundbendor
#SBATCH -p soundbendor
#SBATCH -c 2 --mem=8G -t 02:00:00
#SBATCH -J dcml-survey -o logs/survey_%j.out
python survey_dcml.py survey_counts.json
