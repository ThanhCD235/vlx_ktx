/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { Component, onMounted, onWillStart, onWillUnmount, useState } from "@odoo/owl";

const AUTO_EXPAND_PAGE_STATE = {
    isActive: false,
    isDone: false,
};
const MAX_AUTO_EXPAND_WAIT_RETRIES = 10;
const KTX_LOCATION_LABELS = {
    noi_hoang: "Nội Hoàng Bắc Ninh",
    yen_lu: "Yên Lư Bắc Ninh",
    que_vo_3: "Quế Võ 3 Bắc Ninh",
};

function getLocationCode(value) {
    if (Array.isArray(value)) {
        return value[0] || "";
    }
    if (value && typeof value === "object") {
        return value.value || value.id || "";
    }
    return value || "";
}

function slugifyLocationCode(value) {
    return (
        (value || "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .replace(/[đĐ]/g, "d")
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")
            .replace(/^_+|_+$/g, "") || "khu_vuc"
    );
}

function upsertRecord(records, record, sortField = "name") {
    const nextRecords = [...records.filter((item) => item.id !== record.id), record];
    return nextRecords.sort((left, right) =>
        String(left[sortField] || "").localeCompare(String(right[sortField] || ""))
    );
}

function buildLocationCode(value) {
    return (
        (value || "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .replace(/\u0111/g, "d")
            .replace(/\u0110/g, "D")
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")
            .replace(/^_+|_+$/g, "") || "khu_vuc"
    );
}

function inferRoomGender(subZone, roomGender) {
    if (roomGender) {
        return roomGender;
    }
    return subZone === "male" || subZone === "female" ? subZone : false;
}

function parseStartName(startName, roomsPerFloor) {
    const normalizedName = (startName || "").trim();
    if (!normalizedName) {
        throw new Error("Vui lòng nhập phòng bắt đầu.");
    }

    const match = normalizedName.match(/^(.*?)(\d+)$/);
    if (!match) {
        throw new Error("Phòng bắt đầu phải có đuôi số. Ví dụ: P101.");
    }

    const [, prefix, numericPart] = match;
    const roomDigits = Math.max(2, String(roomsPerFloor || 0).length);
    if (numericPart.length <= roomDigits) {
        throw new Error("Phòng bắt đầu phải gồm cả số tầng và số phòng. Ví dụ: P101.");
    }

    const floorNo = Number.parseInt(numericPart.slice(0, -roomDigits), 10);
    const roomNo = Number.parseInt(numericPart.slice(-roomDigits), 10);
    if (!floorNo || floorNo <= 0) {
        throw new Error("Tầng bắt đầu phải lớn hơn 0.");
    }
    if (!roomNo || roomNo <= 0 || roomNo > roomsPerFloor) {
        throw new Error(`Số phòng bắt đầu phải nằm trong khoảng 1 đến ${roomsPerFloor}.`);
    }

    return { prefix, floorNo, roomNo, roomDigits };
}

function generateRoomNames(startName, quantity, roomsPerFloor) {
    if (!quantity || quantity <= 0) {
        throw new Error("Số phòng cần tạo phải lớn hơn 0.");
    }
    if (!roomsPerFloor || roomsPerFloor <= 0) {
        throw new Error("Số phòng mỗi tầng phải lớn hơn 0.");
    }

    const { prefix, floorNo, roomNo, roomDigits } = parseStartName(startName, roomsPerFloor);
    const roomNames = [];
    let currentFloor = floorNo;
    let currentRoom = roomNo;

    for (let index = 0; index < quantity; index++) {
        roomNames.push(`${prefix}${currentFloor}${String(currentRoom).padStart(roomDigits, "0")}`);
        currentRoom += 1;
        if (currentRoom > roomsPerFloor) {
            currentFloor += 1;
            currentRoom = 1;
        }
    }
    return roomNames;
}

function buildRoomVals(state, site, roomName) {
    const vals = {
        name: roomName,
        x_ktx_site_id: site.id,
        x_ktx_location: site.x_ktx_location,
        x_address: site.address || false,
        max_capacity: state.maxCapacity,
    };
    if (state.subZone) {
        vals.x_sub_zone_gender = state.subZone;
    }
    const roomGender = inferRoomGender(state.subZone, state.roomGender);
    if (roomGender) {
        vals.x_studio_loai_phong = roomGender;
    }
    return vals;
}

class KtxRoomCreateDialog extends Component {
    static template = "vlx_ktx.KtxRoomCreateDialog";
    static components = { Dialog, Many2XAutocomplete };
    static props = {
        close: Function,
        defaultSiteId: { type: Number, optional: true },
        onCreated: { type: Function, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({
            isLoading: true,
            isCreating: false,
            error: "",
            createMode: "single",
            location: "",
            locationId: false,
            locations: [],
            siteId: this.props.defaultSiteId || false,
            sites: [],
            siteAddress: "",
            siteAddressEditable: false,
            roomName: "",
            startName: "P101",
            quantity: 10,
            roomsPerFloor: 10,
            maxCapacity: 4,
            subZone: "",
            roomGender: "",
        });

        onWillStart(async () => {
            const [locations, sites] = await Promise.all([
                this.orm.searchRead("ktx.location", [], ["name", "code"], { order: "name" }),
                this.orm.searchRead("ktx.site", [], ["name", "x_ktx_location", "address"], {
                    order: "x_ktx_location,name",
                }),
            ]);
            this.state.locations = locations.filter((location) => location.code);
            this.state.sites = sites.map((site) => ({
                ...site,
                x_ktx_location: getLocationCode(site.x_ktx_location),
            }));
            if (!this.state.siteId && this.state.sites.length === 1) {
                this.state.siteId = this.state.sites[0].id;
            }
            if (this.selectedSite) {
                this.state.location = this.selectedSite.x_ktx_location || "";
                this.state.siteAddress = this.selectedSite.address || "";
            }
            if (this.selectedLocation) {
                this.state.locationId = this.selectedLocation.id;
            }
            this.state.isLoading = false;
        });
    }

    get selectedLocation() {
        return (
            this.state.locations.find((location) => location.id === this.state.locationId) ||
            this.state.locations.find((location) => location.code === this.state.location) ||
            null
        );
    }

    get selectedSite() {
        return this.state.sites.find((site) => site.id === this.state.siteId) || null;
    }

    get availableSites() {
        if (!this.state.location) {
            return this.state.sites;
        }
        return this.state.sites.filter((site) => site.x_ktx_location === this.state.location);
    }

    get selectedSiteLocationLabel() {
        return this.selectedLocation?.name || KTX_LOCATION_LABELS[this.state.location] || "";
    }

    get selectedSiteAddress() {
        if (this.state.siteAddressEditable) {
            return this.state.siteAddress || "";
        }
        return this.selectedSite?.address || this.state.siteAddress || "";
    }

    get canEditSiteAddress() {
        return this.state.siteAddressEditable;
    }

    get locationAutocompleteProps() {
        return {
            value: this.selectedSiteLocationLabel,
            resModel: "ktx.location",
            fieldString: "Khu vực",
            activeActions: { create: true, createEdit: false, write: true },
            update: this.updateLocationSelection.bind(this),
            quickCreate: this.quickCreateLocation.bind(this),
            getDomain: () => [],
            placeholder: "Nhập hoặc chọn khu vực",
            noSearchMore: true,
            autoSelect: true,
        };
    }

    get siteAutocompleteProps() {
        return {
            value: this.selectedSite?.name || "",
            resModel: "ktx.site",
            fieldString: "Thuộc KTX",
            activeActions: {
                create: Boolean(this.state.location),
                createEdit: false,
                write: true,
            },
            update: this.updateSiteSelection.bind(this),
            quickCreate: this.state.location ? this.quickCreateSite.bind(this) : null,
            getDomain: () =>
                this.state.location ? [["x_ktx_location", "=", this.state.location]] : [],
            context: this.state.location ? { default_x_ktx_location: this.state.location } : {},
            placeholder: this.state.location ? "Nhập hoặc chọn KTX" : "Chọn khu vực trước",
            noSearchMore: true,
            autoSelect: true,
        };
    }

    get previewRoomNames() {
        if (this.state.createMode !== "bulk") {
            return [];
        }
        try {
            return generateRoomNames(
                this.state.startName,
                this.state.quantity,
                this.state.roomsPerFloor
            );
        } catch {
            return [];
        }
    }

    get previewFirstRoom() {
        return this.previewRoomNames[0] || "";
    }

    get previewLastRoom() {
        return this.previewRoomNames.at(-1) || "";
    }

    get previewText() {
        const roomNames = this.previewRoomNames;
        if (!roomNames.length) {
            return "";
        }
        if (roomNames.length <= 6) {
            return roomNames.join(", ");
        }
        return `${roomNames.slice(0, 5).join(", ")} ... ${roomNames.at(-1)}`;
    }

    updateText(fieldName, value) {
        this.state[fieldName] = value;
        this.state.error = "";
    }

    updateInteger(fieldName, value, defaultValue) {
        const parsedValue = Number.parseInt(value, 10);
        this.state[fieldName] = Number.isFinite(parsedValue) ? parsedValue : defaultValue;
        this.state.error = "";
    }

    updateSiteAddress(value) {
        this.state.siteAddress = value;
        this.state.error = "";
    }

    getLocationById(locationId) {
        return this.state.locations.find((location) => location.id === locationId) || null;
    }

    getLocationByCode(locationCode) {
        return this.state.locations.find((location) => location.code === locationCode) || null;
    }

    async readLocation(locationId) {
        const [location] = await this.orm.read("ktx.location", [locationId], ["name", "code"]);
        if (location?.code) {
            this.state.locations = upsertRecord(this.state.locations, location);
        }
        return location || null;
    }

    updateCreateMode(value) {
        this.state.createMode = value;
        this.state.error = "";
    }

    makeUniqueLocationCode(locationName) {
        const baseCode = buildLocationCode(locationName);
        const usedCodes = new Set(this.state.locations.map((location) => location.code));
        if (!usedCodes.has(baseCode)) {
            return baseCode;
        }
        let suffix = 2;
        while (usedCodes.has(`${baseCode}_${suffix}`)) {
            suffix += 1;
        }
        return `${baseCode}_${suffix}`;
    }

    async updateLocationSelection(value) {
        if (!value || !value.length) {
            this.state.location = "";
            this.state.locationId = false;
            this.state.siteId = false;
            this.state.siteAddress = "";
            this.state.siteAddressEditable = false;
            this.state.error = "";
            return;
        }

        const selectedValue = value[0];
        const location =
            this.getLocationById(selectedValue.id) || (await this.readLocation(selectedValue.id));
        if (!location) {
            return;
        }

        this.state.location = location.code;
        this.state.locationId = location.id;
        if (this.selectedSite && this.selectedSite.x_ktx_location !== location.code) {
            this.state.siteId = false;
            this.state.siteAddress = "";
            this.state.siteAddressEditable = false;
        }
        this.state.error = "";
    }

    async quickCreateLocation(name) {
        const locationName = (name || "").trim();
        if (!locationName) {
            return;
        }
        const existingLocation = this.state.locations.find(
            (location) => String(location.name || "").trim().toLowerCase() === locationName.toLowerCase()
        );
        if (existingLocation) {
            await this.updateLocationSelection([{ id: existingLocation.id }]);
            return;
        }

        let locationId = await this.orm.call("ktx.location", "create", [[{
            name: locationName,
            code: this.makeUniqueLocationCode(locationName),
        }]]);
        if (Array.isArray(locationId)) {
            locationId = locationId[0];
        }
        const location = await this.readLocation(locationId);
        if (!location) {
            throw new Error("Không tạo được khu vực mới.");
        }
        this.state.location = location.code;
        this.state.locationId = location.id;
        this.state.siteId = false;
        this.state.siteAddress = "";
        this.state.siteAddressEditable = false;
        this.notification.add(`Đã tạo khu vực ${location.name}.`, { type: "success" });
    }

    async readSite(siteId) {
        const [site] = await this.orm.read("ktx.site", [siteId], ["name", "x_ktx_location", "address"]);
        if (site) {
            const normalizedSite = {
                ...site,
                x_ktx_location: getLocationCode(site.x_ktx_location),
            };
            this.state.sites = upsertRecord(this.state.sites, normalizedSite);
            return normalizedSite;
        }
        return null;
    }

    async updateSiteSelection(value) {
        if (!value || !value.length) {
            this.state.siteId = false;
            this.state.siteAddress = "";
            this.state.siteAddressEditable = false;
            this.state.error = "";
            return;
        }

        const selectedValue = value[0];
        const site = this.state.sites.find((item) => item.id === selectedValue.id) || (await this.readSite(selectedValue.id));
        if (!site) {
            return;
        }

        this.state.siteId = site.id;
        this.state.siteAddress = site.address || "";
        this.state.siteAddressEditable = false;
        if (site.x_ktx_location) {
            this.state.location = site.x_ktx_location;
            this.state.locationId = this.getLocationByCode(site.x_ktx_location)?.id || false;
        }
        this.state.error = "";
    }

    async quickCreateSite(name) {
        if (!this.state.location) {
            throw new Error("Vui lòng chọn khu vực trước khi tạo KTX.");
        }
        const siteName = (name || "").trim();
        if (!siteName) {
            return;
        }
        const existingSite = this.availableSites.find(
            (site) => String(site.name || "").trim().toLowerCase() === siteName.toLowerCase()
        );
        if (existingSite) {
            await this.updateSiteSelection([{ id: existingSite.id }]);
            return;
        }

        let siteId = await this.orm.call("ktx.site", "create", [[{
            name: siteName,
            x_ktx_location: this.state.location,
            address: false,
        }]]);
        if (Array.isArray(siteId)) {
            siteId = siteId[0];
        }
        const site = await this.readSite(siteId);
        if (!site) {
            throw new Error("Không tạo được KTX mới.");
        }
        this.state.siteId = site.id;
        this.state.siteAddress = site.address || "";
        this.state.siteAddressEditable = true;
        this.notification.add(`Đã tạo KTX ${site.name}.`, { type: "success" });
    }

    updateSubZone(value) {
        this.state.subZone = value;
        if (value === "male" || value === "female") {
            this.state.roomGender = value;
        }
        this.state.error = "";
    }

    async ensureSite() {
        if (!this.state.location) {
            throw new Error("Vui lòng chọn khu vực.");
        }
        const site = this.selectedSite;
        if (!site) {
            throw new Error("Vui lòng chọn hoặc tạo KTX.");
        }

        const normalizedAddress = (this.state.siteAddress || "").trim() || false;
        if (this.state.siteAddressEditable && site.address !== normalizedAddress) {
            await this.orm.call("ktx.site", "write", [[site.id], { address: normalizedAddress }]);
            site.address = normalizedAddress;
            this.state.sites = upsertRecord(this.state.sites, site);
            this.state.siteAddress = normalizedAddress || "";
            this.state.siteAddressEditable = false;
        }
        return site;
    }

    async createSingleRoom(site) {
        const roomName = (this.state.roomName || "").trim();
        if (!roomName) {
            throw new Error("Vui lòng nhập tên phòng.");
        }

        const existingRooms = await this.orm.searchRead(
            "hr.applicant.category",
            [
                ["x_ktx_site_id", "=", site.id],
                ["name", "=", roomName],
            ],
            ["id", "name"],
            { limit: 1 }
        );
        if (existingRooms.length) {
            throw new Error(`Phòng ${roomName} đã tồn tại trong KTX ${site.name}.`);
        }

        await this.orm.call("hr.applicant.category", "create", [[buildRoomVals(this.state, site, roomName)]]);
        this.notification.add(`Đã tạo phòng ${roomName} cho KTX ${site.name}.`, {
            type: "success",
        });
    }

    async createBulkRooms(site) {
        const roomNames = generateRoomNames(
            this.state.startName,
            this.state.quantity,
            this.state.roomsPerFloor
        );
        const existingRooms = await this.orm.searchRead(
            "hr.applicant.category",
            [
                ["x_ktx_site_id", "=", site.id],
                ["name", "in", roomNames],
            ],
            ["name"]
        );
        if (existingRooms.length) {
            const duplicateNames = existingRooms.map((room) => room.name).sort();
            const previewDuplicates = duplicateNames.slice(0, 10).join(", ");
            const suffix = duplicateNames.length > 10 ? ", ..." : "";
            throw new Error(
                `Các phòng sau đã tồn tại trong KTX ${site.name}: ${previewDuplicates}${suffix}`
            );
        }

        await this.orm.call(
            "hr.applicant.category",
            "create",
            [roomNames.map((roomName) => buildRoomVals(this.state, site, roomName))]
        );
        this.notification.add(
            `Đã tạo ${roomNames.length} phòng từ ${roomNames[0]} đến ${roomNames.at(-1)} cho KTX ${site.name}.`,
            { type: "success" }
        );
    }

    async onConfirm() {
        if (this.state.isCreating) {
            return;
        }

        this.state.error = "";
        try {
            const site = await this.ensureSite();
            if (!this.state.maxCapacity || this.state.maxCapacity <= 0) {
                throw new Error("Suc chua moi phong phai lon hon 0.");
            }

            this.state.isCreating = true;
            if (this.state.createMode === "bulk") {
                await this.createBulkRooms(site);
            } else {
                await this.createSingleRoom(site);
            }

            if (this.props.onCreated) {
                await this.props.onCreated();
            }
            this.props.close();
        } catch (error) {
            this.state.error = error.message || _t("Không thể tạo phòng.");
        } finally {
            this.state.isCreating = false;
        }
    }
}

patch(ListController.prototype, {
    isVlxKtxRoomTagsList() {
        return (
            this.props.resModel === "hr.applicant.category" &&
            (this.props.archInfo.className || "")
                .split(/\s+/)
                .filter(Boolean)
                .includes("vlx_ktx_room_tags_list")
        );
    },

    setup() {
        super.setup(...arguments);

        if (!this.isVlxKtxRoomTagsList()) {
            return;
        }

        this.__vlxAutoExpandDone = AUTO_EXPAND_PAGE_STATE.isDone;
        this.__vlxAutoExpandClaimed = false;
        this.__vlxAutoExpandAborted = false;
        this.__vlxAutoExpandTimer = null;
        this.__vlxAutoExpandRetryCount = 0;
        this.__vlxAutoExpandClickHandler = null;

        const clearAutoExpandTimer = () => {
            if (this.__vlxAutoExpandTimer) {
                clearTimeout(this.__vlxAutoExpandTimer);
                this.__vlxAutoExpandTimer = null;
            }
        };

        const removeAutoExpandListener = () => {
            if (this.__vlxAutoExpandClickHandler) {
                document.removeEventListener("pointerdown", this.__vlxAutoExpandClickHandler, true);
                this.__vlxAutoExpandClickHandler = null;
            }
        };

        const releaseAutoExpandClaim = () => {
            clearAutoExpandTimer();
            removeAutoExpandListener();
            if (this.__vlxAutoExpandClaimed) {
                AUTO_EXPAND_PAGE_STATE.isActive = false;
                this.__vlxAutoExpandClaimed = false;
            }
        };

        const finishAutoExpand = () => {
            this.__vlxAutoExpandDone = true;
            AUTO_EXPAND_PAGE_STATE.isDone = true;
            releaseAutoExpandClaim();
        };

        const cancelAutoExpand = () => {
            this.__vlxAutoExpandAborted = true;
            clearAutoExpandTimer();
            removeAutoExpandListener();
            if (!this.__vlxAutoExpandDone && this.__vlxAutoExpandClaimed) {
                AUTO_EXPAND_PAGE_STATE.isActive = false;
                this.__vlxAutoExpandClaimed = false;
            }
        };

        const scheduleAutoExpand = (delay) => {
            clearAutoExpandTimer();
            this.__vlxAutoExpandTimer = setTimeout(runAutoExpand, delay);
        };

        const expandGroupList = async (groupList) => {
            if (this.__vlxAutoExpandDone || this.__vlxAutoExpandAborted || !groupList?.isGrouped) {
                return;
            }

            for (const group of groupList.groups || []) {
                if (this.__vlxAutoExpandDone || this.__vlxAutoExpandAborted) {
                    return;
                }
                if (group.isFolded) {
                    await group.toggle();
                }
                if (group.list?.isGrouped) {
                    await expandGroupList(group.list);
                }
            }
        };

        const runAutoExpand = async () => {
            if (this.__vlxAutoExpandDone || this.__vlxAutoExpandAborted) {
                return;
            }

            const rootList = this.model?.root;
            if (!rootList) {
                this.__vlxAutoExpandRetryCount += 1;
                if (this.__vlxAutoExpandRetryCount <= MAX_AUTO_EXPAND_WAIT_RETRIES) {
                    scheduleAutoExpand(150);
                    return;
                }
                finishAutoExpand();
                return;
            }

            this.__vlxAutoExpandRetryCount = 0;
            if (!rootList.isGrouped || !rootList.groups?.length) {
                finishAutoExpand();
                return;
            }

            await expandGroupList(rootList);

            if (!this.__vlxAutoExpandAborted) {
                finishAutoExpand();
            }
        };

        const onExternalGroupClick = (ev) => {
            if (this.__vlxAutoExpandDone || this.__vlxAutoExpandAborted) {
                return;
            }
            if (
                ev.target.closest(
                    ".o_view_controller.vlx_ktx_room_tags_list .o_list_table tr.o_group_header"
                )
            ) {
                finishAutoExpand();
            }
        };

        onMounted(() => {
            if (AUTO_EXPAND_PAGE_STATE.isDone || AUTO_EXPAND_PAGE_STATE.isActive || this.__vlxAutoExpandDone) {
                return;
            }

            AUTO_EXPAND_PAGE_STATE.isActive = true;
            this.__vlxAutoExpandClaimed = true;
            this.__vlxAutoExpandClickHandler = onExternalGroupClick;
            document.addEventListener("pointerdown", this.__vlxAutoExpandClickHandler, true);
            scheduleAutoExpand(80);
        });

        onWillUnmount(() => {
            cancelAutoExpand();
        });
    },

    async onClickCreate() {
        if (this.isVlxKtxRoomTagsList()) {
            let defaultSiteId = undefined;
            for (const [, section] of this.env.searchModel?.sections || []) {
                if (section.fieldName === "x_ktx_site_id" && section.activeValueId) {
                    defaultSiteId = section.activeValueId;
                    break;
                }
            }
            this.dialogService.add(KtxRoomCreateDialog, {
                defaultSiteId,
                onCreated: async () => {
                    await this.model.load();
                },
            });
            return;
        }
        return super.onClickCreate(...arguments);
    },
});
