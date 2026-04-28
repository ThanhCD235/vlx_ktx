/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { ListController } from "@web/views/list/list_controller";
import { Record } from "@web/model/relational_model/record";

const KTX_LIST_CLASS = "vlx_ktx_room_tags_list";

patch(ListRenderer.prototype, {
    isKtxRoomTagsList() {
        return (
            this.props.list.resModel === "hr.applicant.category" &&
            (this.props.archInfo.className || "")
                .split(/\s+/)
                .filter(Boolean)
                .includes(KTX_LIST_CLASS)
        );
    },

    isKtxLocationGroup(group) {
        return this.isKtxRoomTagsList() && group?.groupByField?.name === "x_ktx_location";
    },

    isKtxSiteGroup(group) {
        return (
            this.isKtxRoomTagsList() &&
            group?.groupByField?.name === "x_ktx_site_id" &&
            Boolean(group?.record?.resId)
        );
    },

    getKtxGroupRecordField(group, fieldName) {
        return group?.record?.data?.[fieldName] || group?.values?.[fieldName] || false;
    },

    getKtxSiteAddress(group) {
        return this.getKtxGroupRecordField(group, "address");
    },

    getKtxSiteGroupNameCellColSpan(group) {
        if (!this.isKtxSiteGroup(group)) {
            return this.getGroupNameCellColSpan(group);
        }
        return 1 + (this.hasSelectors ? 1 : 0);
    },

    getKtxSiteGroupActionCellColSpan(group) {
        if (!this.isKtxSiteGroup(group)) {
            return 0;
        }
        return 1;
    },

    getKtxSiteGroupPagerCellColSpan(group) {
        if (!this.isKtxSiteGroup(group)) {
            return 0;
        }
        const firstAggregateIndex = this.getFirstAggregateIndex(group);
        if (firstAggregateIndex < 0) {
            return 1;
        }
        return Math.max(1, firstAggregateIndex - 2);
    },

    getKtxSiteGroupRecords(group) {
        if (!group) {
            return [];
        }
        if (group.list?.isGrouped) {
            return group.list.groups.flatMap((childGroup) => this.getKtxSiteGroupRecords(childGroup));
        }
        return group.list?.records || [];
    },

    hasSelectedKtxSiteGroupRecords(group) {
        return this.getKtxSiteGroupRecords(group).some((record) => record.selected);
    },

    isKtxSiteGroupSelected(group) {
        const records = this.getKtxSiteGroupRecords(group);
        return Boolean(records.length) && records.every((record) => record.selected);
    },

    getKtxGroupRowClass(group) {
        if (!this.isKtxRoomTagsList()) {
            return "";
        }

        const classNames = ["vlx_ktx_group_row"];
        if (this.isKtxLocationGroup(group)) {
            classNames.push("vlx_ktx_group_row_location");
        } else if (this.isKtxSiteGroup(group)) {
            classNames.push("vlx_ktx_group_row_site");
            if (this.isKtxSiteGroupSelected(group)) {
                classNames.push("vlx_ktx_group_row_selected");
            } else if (this.hasSelectedKtxSiteGroupRecords(group)) {
                classNames.push("vlx_ktx_group_row_partial");
            }
        }
        return classNames.join(" ");
    },

    async toggleKtxSiteGroupSelection(group) {
        if (!this.canSelectRecord || !this.isKtxSiteGroup(group)) {
            return;
        }

        if (!group.list.records.length && group.count) {
            await group.list.load();
        }

        const records = this.getKtxSiteGroupRecords(group);
        if (!records.length) {
            return;
        }

        const shouldSelect = !records.every((record) => record.selected);
        for (const record of records) {
            record.toggleSelection(shouldSelect);
        }
        this.lastCheckedRecord = records.at(-1);
    },
});

patch(ListController.prototype, {
    /**
     * @override
     */
    async saveRecord(record, list) {
        try {
            const result = await super.saveRecord(...arguments);
            // Force list reload to refresh group headers after successful saving
            if (
                this.props.resModel === "hr.applicant.category" &&
                this.model && typeof this.model.load === 'function'
            ) {
                // Wait for server-side recomputes to fully commit and settle in the DB
                await new Promise(resolve => setTimeout(resolve, 500));
                // Reload at the model level to bypass all local caches for group aggregates
                await this.model.load();
            }
            return result;
        } catch (error) {
            if (
                this.props.resModel === "hr.applicant.category" &&
                (this.props.archInfo.className || "").includes(KTX_LIST_CLASS)
            ) {
                // Discard changes to revert UI to last valid state
                if (record && typeof record.discard === 'function') {
                    await record.discard();
                }
                // Reload list to ensure UI is clean
                if (this.model && this.model.root && typeof this.model.root.load === 'function') {
                    await this.model.root.load();
                }
            }
            throw error;
        }
    },
});

patch(Record.prototype, {
    /**
     * Pre-emptive validation for room capacity
     * @override
     */
    async update(changes, options) {
        if (this.resModel === "hr.applicant.category" && "max_capacity" in changes) {
            const newCapacity = changes.max_capacity;
            const occupiedCount = (this.data && this.data.occupied_count) || 0;
            
            if (newCapacity !== false && newCapacity !== null && newCapacity < occupiedCount) {
                // Show alert and reject the update
                window.alert(
                    `Sức chứa (${newCapacity}) không thể nhỏ hơn số người đang ở (${occupiedCount}).`
                );
                
                // Explicitly discard changes and reload to force UI revert
                if (typeof this.discard === 'function') {
                    this.discard().then(() => {
                        if (this.model && this.model.root && typeof this.model.root.load === 'function') {
                            this.model.root.load();
                        }
                    });
                }
                
                return; 
            }
        }
        return super.update(...arguments);
    },
});

ListRenderer.groupRowTemplate = "vlx_ktx.ListRenderer.GroupRow";
