/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { SearchModel } from "@web/search/search_model";

/**
 * KTX Multi-Way Cascade (Version 1.0.34):
 * 1. Location (one) -> Filters KTX list (handled server-side)
 * 2. KTX (one) -> Automatically selects Location
 * 3. Khu (Selection) -> Automatically selects Gioi tinh (Nam/Nu)
 *
 * Auto-expand is handled separately in auto_expand.js so it only runs once
 * per interface load and then stops completely.
 */

patch(SearchModel.prototype, {
    async _fetchSections(categoriesToLoad, filtersToLoad) {
        await super._fetchSections(categoriesToLoad, filtersToLoad);
        if (this.resModel !== "hr.applicant.category") return;

        // Fetch Site -> Location mapping for reverse sync
        let siteSection = null;
        for (const [, sec] of this.sections) {
            if (sec.fieldName === "x_ktx_site_id") {
                siteSection = sec;
                break;
            }
        }
        if (!siteSection || !siteSection.values) return;

        const siteIds = [...siteSection.values.keys()].filter(Boolean);
        if (!siteIds.length) return;

        try {
            const results = await this.orm.read("ktx.site", siteIds, ["x_ktx_location"]);
            this.__ktxSiteLocMap = {};
            for (const record of results) {
                this.__ktxSiteLocMap[record.id] = record.x_ktx_location;
            }
        } catch {
            // Ignore mapping failures so the search panel never crashes.
        }
    },

    toggleCategoryValue(sectionId, valueId) {
        const section = this.sections.get(sectionId);

        if (this.resModel === "hr.applicant.category" && section) {
            // Sync KTX -> Location
            if (section.fieldName === "x_ktx_site_id" && valueId) {
                const mappedLoc = this.__ktxSiteLocMap?.[valueId];
                if (mappedLoc) {
                    let locSectionToken = null;
                    for (const [token, sec] of this.sections) {
                        if (sec.fieldName === "x_ktx_location") {
                            locSectionToken = token;
                            break;
                        }
                    }
                    if (locSectionToken) {
                        const locSection = this.sections.get(locSectionToken);
                        if (locSection) {
                            locSection.activeValueId = mappedLoc;
                        }
                    }
                }
            }

            // Sync Khu -> Gioi tinh
            if (
                section.fieldName === "x_sub_zone_gender" &&
                (valueId === "male" || valueId === "female")
            ) {
                let genderSectionToken = null;
                for (const [token, sec] of this.sections) {
                    if (sec.fieldName === "x_studio_loai_phong") {
                        genderSectionToken = token;
                        break;
                    }
                }
                if (genderSectionToken) {
                    const genderSection = this.sections.get(genderSectionToken);
                    if (genderSection) {
                        genderSection.activeValueId = valueId;
                    }
                }
            }
        }

        return super.toggleCategoryValue(sectionId, valueId);
    },
});
