

git checkout -b r11.0

./packaging/_run_make_release.sh 11.0.0 100

git add -all

git commit -a -m "creating models links and cleaning up model files for release 11.0"
