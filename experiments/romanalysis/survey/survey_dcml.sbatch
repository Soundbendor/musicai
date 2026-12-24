#!/bin/bash
#SBATCH -A soundbendor
#SBATCH -p soundbendor
#SBATCH -c 2 --mem=8G -t 02:00:00
#SBATCH -J dcml-survey -o logs/survey_%j.out
# Submit from this folder (the logs/ folder must exist), with the musicai environment active
# and MUSICAI_DCML_DIR set to a local clone of the DCML Distant Listening Corpus.
cd "${SLURM_SUBMIT_DIR:-.}" || exit 1
python survey_dcml.py survey_counts.json
