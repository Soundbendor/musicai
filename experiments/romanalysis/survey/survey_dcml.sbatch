#!/bin/bash
#SBATCH -A soundbendor
#SBATCH -p soundbendor
#SBATCH -c 2 --mem=8G -t 02:00:00
#SBATCH -J dcml-survey -o /nfs/guille/eecs_research/soundbendor/donnellp/claude/research/symbolic/musicai/experiments/romanalysis/survey/logs/survey_%j.out
/nfs/guille/eecs_research/soundbendor/donnellp/miniconda/envs/musicai/bin/python /nfs/guille/eecs_research/soundbendor/donnellp/claude/research/symbolic/musicai/experiments/romanalysis/survey/survey_dcml.py /nfs/guille/eecs_research/soundbendor/donnellp/claude/research/symbolic/musicai/experiments/romanalysis/survey/survey_counts.json
