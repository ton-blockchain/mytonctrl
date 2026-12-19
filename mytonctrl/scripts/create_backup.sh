dest="mytonctrl_backup_$(hostname)_$(date +%s).tar.gz"
mtc_dir="$HOME/.local/share/mytoncore"
is_controller_container() {
    [ "${MYTONCTRL_CONTAINER:-}" = "1" ] || [ -f /etc/mytonctrl-container ]
}

if is_controller_container; then
    user=$(id -un)
else
    user=${SUDO_USER:-$(logname)}
fi
ton_dir="/var/ton-work"
db_dir=""
keys_dir="/var/ton-work/keys"
# Get arguments
while getopts d:m:t:b:k:u: flag
do
	case "${flag}" in
		d) dest=${OPTARG};;
    m) mtc_dir=${OPTARG};;
    t) ton_dir=${OPTARG};;
    b) db_dir=${OPTARG};;
    k) keys_dir=${OPTARG};;
    u) user=${OPTARG};;
    *)
        echo "Flag -${flag} is not recognized. Aborting"
        exit 1 ;;
	esac
done

if [ -z "$db_dir" ]; then
	db_dir="$ton_dir/db"
fi

COLOR='\033[92m'
ENDC='\033[0m'

tmp_dir="/tmp/mytoncore/backupv2"
trap 'rm -rf "$tmp_dir"' EXIT
rm -rf $tmp_dir
mkdir -p $tmp_dir
mkdir $tmp_dir/db

cp $db_dir/config.json ${tmp_dir}/db
cp -r $db_dir/keyring ${tmp_dir}/db || exit 3  # make sure keyring is copied
if [ -f "$db_dir/collators-list.json" ]; then
	cp "$db_dir/collators-list.json" ${tmp_dir}/db
else
	echo '{}' > ${tmp_dir}/db/collators-list.json
fi
cp -r $keys_dir ${tmp_dir}
cp -r $mtc_dir $tmp_dir
rm -rf "$tmp_dir/mytoncore/venv"

python3 -c "import json;f=open('${tmp_dir}/db/config.json');json.load(f);f.close()" || exit 1  # Check if config.json is copied correctly
python3 -c "import json;f=open('${tmp_dir}/mytoncore/mytoncore.db');json.load(f);f.close()" || exit 2  # Check if mytoncore.db is copied correctly

echo -e "${COLOR}[1/2]${ENDC} Copied files to ${tmp_dir}"

tar -zcf $dest -C $tmp_dir .

if ! is_controller_container; then
	chown $user:$user $dest
fi

echo -e "${COLOR}[2/2]${ENDC} Backup successfully created in ${dest}!"

echo -e "If you wish to use archive package to migrate node to different machine please make sure to stop validator and mytoncore on donor (this) host prior to migration."
