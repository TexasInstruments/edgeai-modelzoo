# Copyright (c) 2018-2021, Texas Instruments
# All Rights Reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# * Redistributions of source code must retain the above copyright notice, this
#   list of conditions and the following disclaimer.
#
# * Redistributions in binary form must reproduce the above copyright notice,
#   this list of conditions and the following disclaimer in the documentation
#   and/or other materials provided with the distribution.
#
# * Neither the name of the copyright holder nor the names of its
#   contributors may be used to endorse or promote products derived from
#   this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.



import os
import shutil
import glob
import sys
import argparse
import subprocess
import tempfile
import yaml


# Model file extensions and related files
check_extensions = ['.onnx', '_model.onnx', '.pb', '_model.pb', '.tflite', '_model.tflite', '.caffemodel', '_model.caffemodel', '.prototxt', '.params', '_model.params', '.log', '_checkpoint.pth', '_model.pth', '.pth', '.json', '_result.log', '_readme.txt', '_license.txt', '_config.yaml']
check_extensions += [m+'.link' for m in check_extensions]

config_extensions = ['_config.yaml']

# is this the same list as the supported_ext in create_models_links.py 
remove_extensions = ['.tf', '.tflite', '.pth', '.pt', '.ptl', '.onnx', '.json', '.params', '.caffemodel', '.log']


def str_to_bool(v):
    if v.lower() in ('0', 'false', 'null', 'none', 'no'):
        return False
    elif v.lower() in ('1', 'true', 'yes'):
        return True
    else:
        return bool(v)
    

def check_matching_pattern(file_name, patterns):
    is_model_file = any(file_name.endswith(ext) for ext in patterns)
    return is_model_file


def get_config_path(file_path, model_shortlist):
    """Check if a config file exists for the given model name in the same directory"""
    file_path_basename = None
    for model_ext in check_extensions:
        if file_path.endswith(model_ext):
            file_path_basename = file_path[:-len(model_ext)]
            break

    if file_path_basename:
        for config_ext in config_extensions:
            config_path = file_path_basename + config_ext  
            if os.path.exists(config_path):
                with open(config_path) as fp:
                    config_dict = yaml.safe_load(fp)
                    model_shortlist_for_model = config_dict.get('model_info', {}).get('model_shortlist', None)
                    if model_shortlist_for_model is not None and model_shortlist_for_model <= model_shortlist:
                        return config_path, True
                    else:
                        return config_path, False

    return None, False

def main(**kwargs):
    """
    Clean up model files that don't have corresponding config files
    
    Args:
        dry_run (bool): If True, only print what would be removed without actually removing
    """

    models_path = kwargs['models_path']
    dry_run = kwargs['dry_run']
    model_shortlist = kwargs['model_shortlist']
    branch = kwargs.get('branch', None)

    if not branch:
        print("No branch name given (use --branch <name>). Exiting without doing anything.")
        return

    if not os.path.exists(models_path):
        print(f"Models path '{models_path}' does not exist!")
        return
    
    print(f"Scanning for model files in: {models_path}")
    
    files_to_remove = []
    files_to_keep = []
    
    # Walk through all directories
    for root, dirs, files in os.walk(models_path):
        for file in files:
            filepath = os.path.join(root, file)
            
            # Check if this is a model file (candidate for removal)
            is_model_file = check_matching_pattern(file, check_extensions)
            remove_file = check_matching_pattern(file, remove_extensions)
            
            if is_model_file:
                # Check if corresponding config file exists in the same directory
                config_path, has_valid_config = get_config_path(filepath, model_shortlist)
                # keep the file if it has a config file and meets the model_shortlist criteria 
                # and also if it is not in the remove_extensions list
                if (not has_valid_config) or remove_file:
                    files_to_remove.append(filepath)
                    print(f"REMOVE: {filepath} (no config found or model_shortlist did not match)")
                else:
                    files_to_keep.append(filepath)
                    print(f"KEEP: {filepath} (has config: {config_path})")
                #
            else:
                # Not a model file, so keep it
                files_to_keep.append(filepath)
    
    # Report findings
    print(f"\nSummary:")
    print(f"  Total files scanned: {len(files_to_keep) + len(files_to_remove)}")
    print(f"  Model files to keep: {len([f for f in files_to_keep if any(f.endswith(ext) for ext in check_extensions)])}")
    print(f"  Model files to remove: {len(files_to_remove)}")
    print(f"  Other files (kept): {len([f for f in files_to_keep if not any(f.endswith(ext) for ext in check_extensions)])}")
    
    if files_to_remove:
        print(f"\nModel files that would be removed:")
        for file in sorted(files_to_remove):
            print(f"  - {file}")
    else:
        print(f"\nNo model files found without config files!")
    
    # Remove the files from the history of the branch using git filter-repo
    if files_to_remove:
        # paths relative to the repo root (cwd), with forward slashes; 'literal:' avoids glob interpretation
        rel_paths = [os.path.relpath(f).replace(os.sep, '/') for f in files_to_remove]
        # the temp file is deleted automatically when the with block exits
        with tempfile.NamedTemporaryFile('w', suffix='.txt', prefix='filter_repo_paths_') as tf:
            tf.write('\n'.join('literal:' + p for p in rel_paths) + '\n')
            tf.flush()
            cmd = ['git', 'filter-repo', '--invert-paths', '--paths-from-file', tf.name,
                   '--refs', branch, '--force']
            print(f"\nCommand: {' '.join(cmd)}")
            if dry_run:
                print(f"DRY RUN: Would remove {len(rel_paths)} files from branch '{branch}'")
            else:
                print(f"\nRemoving {len(rel_paths)} files from the history of branch '{branch}'...")
                subprocess.run(cmd, check=True)
            #
        #

    return files_to_remove, files_to_keep

if __name__ == "__main__":
    # Run in dry-run mode by default for safety
    print(f'argv: {sys.argv}')
    # the cwd must be the root of the respository
    if os.path.split(os.getcwd())[-1] == 'scripts':
        os.chdir('../')
    #

    parser = argparse.ArgumentParser(argument_default=argparse.SUPPRESS)
    parser.add_argument('--models_path', type=str, default='./models')
    parser.add_argument('--dry_run', type=str_to_bool, default=1)
    parser.add_argument('--model_shortlist', type=int, default=None, help='Only keep models with model_shortlist <= this value. eg. 100 If None, keep all models with config files.')
    parser.add_argument('--branch', type=str, default=None, help='Branch whose history is rewritten with git filter-repo. If not given, nothing is done.')
    cmds = parser.parse_args()

    kwargs = vars(cmds)
    if not kwargs.get('branch'):
        print("No branch name given (use --branch <name>). Exiting without doing anything.")
        sys.exit(0)
    #
    print(f"Running cleanup_model_files with arguments: {kwargs}")
    print("Press enter to continue...")
    input()
    
    main(**kwargs)
