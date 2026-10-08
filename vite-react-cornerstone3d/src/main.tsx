/**
 * Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

import ReactDOM from 'react-dom/client'
import { App } from './App.tsx'
import './index.css'

const demoVolumeUrl = (path: string): string =>
  new URL(path, window.location.origin).href

const standaloneProps = {
  args: {
    base_volume_url: demoVolumeUrl('/hippo_shifted.nii'),
    mask_volume_url: demoVolumeUrl('/multi_region_mask.nii'),
    layer_name: 'Demo segmentation',
    region_metadata: {},
    voi_range: [0, 9],
    initial_slice: 30,
  },
  width: 1200,
  disabled: false,
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <App {...standaloneProps} />,
)
