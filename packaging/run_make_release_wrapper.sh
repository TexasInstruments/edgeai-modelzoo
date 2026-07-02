

git checkout -b r11.2

./packaging/_run_make_release.sh 11.2.0 100

git add -all

git commit -a -m "creating models links and cleaning up model files for release 11.2"
